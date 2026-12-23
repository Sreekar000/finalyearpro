import json
import logging
from typing import Any, Dict, List, Optional
import requests
from sqlalchemy.orm import Session

from app.config import settings
from app.models import AIExplanationHistory, BacktestResult, FinalSignal

logger = logging.getLogger(__name__)


def _collect_condition_buckets(breakdown: List[Dict[str, Any]]) -> tuple[List[Dict], List[Dict], List[Dict]]:
    satisfied: List[Dict] = []
    failed: List[Dict] = []
    weak: List[Dict] = []
    for strat in breakdown or []:
        sname = strat.get("strategy_name", "Strategy")
        for c in strat.get("condition_results", []):
            item = {
                "strategy": sname,
                "label": c.get("label"),
                "indicator": c.get("indicator"),
                "operator": c.get("operator"),
                "actual": c.get("actual"),
                "expected": c.get("expected"),
                "status": c.get("status"),
                "margin_pct": c.get("margin_pct"),
            }
            if c.get("status") == "PASS":
                satisfied.append(item)
                # Weak condition: passed barely (within 5% margin)
                if item["margin_pct"] is not None and abs(item["margin_pct"]) <= 5.0:
                    weak.append(item)
            elif c.get("status") == "FAIL":
                failed.append(item)
    return satisfied, failed, weak


def _build_grounded_explanation(
    sig: FinalSignal,
    satisfied: List[Dict],
    failed: List[Dict],
    weak: List[Dict],
    backtest_summary: Optional[str],
) -> tuple[str, str, List[str]]:
    decision = sig.final_decision
    sym = sig.symbol
    breakdown = sig.strategy_breakdown or []
    buy_names = [s["strategy_name"] for s in breakdown if s.get("signal") == "BUY"]
    sell_names = [s["strategy_name"] for s in breakdown if s.get("signal") == "SELL"]
    hold_names = [s["strategy_name"] for s in breakdown if s.get("signal") == "HOLD"]

    parts: List[str] = []
    parts.append(
        f"[Factual Rule Summary] The decision-support engine generated a {decision} signal for {sym} "
        f"(agreement: {sig.agreement_level}, conflict mode: {sig.conflict_rule_applied}, "
        f"data source: {sig.data_source or 'unknown'})."
    )
    if buy_names:
        parts.append(f"BUY signals ({len(buy_names)}): {', '.join(buy_names)}.")
    if sell_names:
        parts.append(f"SELL signals ({len(sell_names)}): {', '.join(sell_names)}.")
    if hold_names:
        parts.append(f"HOLD signals ({len(hold_names)}): {', '.join(hold_names)}.")

    if satisfied:
        top_sat = "; ".join(f"{c['label']} (actual {c['actual']})" for c in satisfied[:5])
        parts.append(f"Key satisfied conditions: {top_sat}.")
    if failed:
        top_fail = "; ".join(f"{c['label']} (actual {c['actual']} vs {c['expected']})" for c in failed[:5])
        parts.append(f"Key failed conditions: {top_fail}.")

    ml = sig.ml_summary
    if ml:
        ml_interp = (
            f"Supporting ML Analysis ({ml.get('model_name')}): {ml.get('signal_label')} "
            f"with {ml.get('probability_up', 0) * 100:.1f}% probability for '{ml.get('target_definition')}'. "
            "ML output is strictly supporting evidence and does not guarantee future performance."
        )
    else:
        ml_interp = "No trained ML model output was available for this evaluation."

    parts.append(f"[Model Interpretation] {ml_interp}")
    if backtest_summary:
        parts.append(f"[Historical Backtest Context] {backtest_summary}")

    if sig.warnings:
        parts.append(f"[Data Warnings] {' | '.join(sig.warnings[:3])}")

    parts.append(
        "[Disclaimer] This explanation is grounded strictly in structured rule, strategy, and model outputs. "
        "It does not constitute financial advice or guarantee investment returns."
    )

    suggestions: List[str] = []
    if weak:
        suggestions.append(
            f"Review borderline conditions ({len(weak)} passed within 5% margin) — consider widening thresholds or adding volume/trend confirmation."
        )
    if sig.agreement_level == "Conflicted":
        suggestions.append("Resolve strategy conflicts by checking whether momentum vs valuation timeframes align with your investment horizon.")
    if sig.warnings:
        suggestions.append("Refresh missing fundamental/historical data before acting on signals with INSUFFICIENT_DATA warnings.")
    if not suggestions:
        suggestions.append("Backtest the active strategy set over multiple market regimes (bull, sideways, drawdown) before deploying capital.")

    return " ".join(parts), ml_interp, suggestions


def _call_llm(prompt: str) -> Optional[tuple[str, str, str]]:
    """Call configured LLM provider using environment credentials only. Never alters final signal."""
    provider = (settings.LLM_PROVIDER or "none").strip().lower()
    system_msg = (
        "You are a financial decision-support explainer. Use ONLY the exact structured JSON facts provided. "
        "Never invent or alter numbers, never change the final BUY/SELL/HOLD decision, "
        "clearly distinguish factual data from interpretation, and remind users that outputs are not guarantees."
    )

    try:
        if provider == "openai" and settings.OPENAI_API_KEY:
            resp = requests.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {settings.OPENAI_API_KEY}", "Content-Type": "application/json"},
                json={
                    "model": settings.OPENAI_MODEL,
                    "messages": [{"role": "system", "content": system_msg}, {"role": "user", "content": prompt}],
                    "temperature": 0.2,
                    "max_tokens": 550,
                },
                timeout=20,
            )
            if resp.status_code == 200:
                text = resp.json()["choices"][0]["message"]["content"].strip()
                return text, "openai", settings.OPENAI_MODEL

        elif provider == "gemini" and settings.GEMINI_API_KEY:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.GEMINI_MODEL}:generateContent?key={settings.GEMINI_API_KEY}"
            resp = requests.post(
                url,
                json={"contents": [{"parts": [{"text": f"{system_msg}\n\n{prompt}"}]}]},
                timeout=20,
            )
            if resp.status_code == 200:
                text = resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
                return text, "gemini", settings.GEMINI_MODEL

        elif provider == "anthropic" and settings.ANTHROPIC_API_KEY:
            resp = requests.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": settings.ANTHROPIC_API_KEY,
                    "anthropic-version": "2023-06-01",
                    "Content-Type": "application/json",
                },
                json={
                    "model": settings.ANTHROPIC_MODEL,
                    "max_tokens": 550,
                    "system": system_msg,
                    "messages": [{"role": "user", "content": prompt}],
                },
                timeout=20,
            )
            if resp.status_code == 200:
                text = resp.json()["content"][0]["text"].strip()
                return text, "anthropic", settings.ANTHROPIC_MODEL
    except Exception as exc:
        logger.warning("LLM explanation call failed (%s): %s", provider, exc)
    return None


def generate_explanation(
    db: Session,
    final_signal: FinalSignal,
    user_id: Optional[int] = None,
    use_llm: bool = True,
) -> Dict[str, Any]:
    satisfied, failed, weak = _collect_condition_buckets(final_signal.strategy_breakdown or [])

    # Retrieve latest backtest context (RAG-style factual grounding)
    latest_bt = (
        db.query(BacktestResult)
        .filter(BacktestResult.symbol == final_signal.symbol)
        .order_by(BacktestResult.created_at.desc())
        .first()
    )
    bt_summary = None
    if latest_bt:
        bt_summary = (
            f"Latest backtest ({latest_bt.strategy_name}, {latest_bt.start_date} to {latest_bt.end_date}): "
            f"total return {latest_bt.total_return_pct:+.2f}% vs benchmark {latest_bt.benchmark_return_pct or 'N/A'}%, "
            f"CAGR {latest_bt.cagr_pct}%, max drawdown {latest_bt.max_drawdown_pct}%, "
            f"win rate {latest_bt.win_rate_pct}%, Sharpe {latest_bt.sharpe_ratio}."
        )

    factual_summary = {
        "symbol": final_signal.symbol,
        "final_decision": final_signal.final_decision,
        "confidence_score": final_signal.confidence_score,
        "agreement_level": final_signal.agreement_level,
        "conflict_rule_applied": final_signal.conflict_rule_applied,
        "user_rules_signal": final_signal.user_rules_signal,
        "predefined_signal": final_signal.predefined_signal,
        "ml_signal": final_signal.ml_signal,
        "ml_summary": final_signal.ml_summary,
        "data_source": final_signal.data_source,
        "data_timestamp": final_signal.data_timestamp.isoformat() if final_signal.data_timestamp else None,
        "warnings": final_signal.warnings or [],
        "backtest_summary": bt_summary,
    }

    grounded_text, ml_interp, suggestions = _build_grounded_explanation(
        final_signal, satisfied, failed, weak, bt_summary
    )

    explanation_text = grounded_text
    provider = "grounded-local"
    model_name = "deterministic-rag-v1"
    is_llm = False

    if use_llm and (settings.LLM_PROVIDER or "none").lower() != "none":
        prompt = (
            "Explain this stock decision clearly in 2-3 short paragraphs, separating "
            "'Factual Data' and 'Model Interpretation'. Do NOT change the decision or invent numbers.\n\n"
            f"STRUCTURED_OUTPUT={json.dumps(factual_summary, default=str)}\n"
            f"SATISFIED_CONDITIONS={json.dumps(satisfied[:8])}\n"
            f"FAILED_CONDITIONS={json.dumps(failed[:8])}\n"
            f"WEAK_CONDITIONS={json.dumps(weak[:5])}\n"
        )
        llm_res = _call_llm(prompt)
        if llm_res:
            explanation_text, provider, model_name = llm_res
            is_llm = True

    rec = AIExplanationHistory(
        stock_id=final_signal.stock_id,
        final_signal_id=final_signal.id,
        user_id=user_id,
        symbol=final_signal.symbol,
        decision=final_signal.final_decision,
        provider=provider,
        model_name=model_name,
        is_llm_generated=is_llm,
        explanation_text=explanation_text,
        factual_summary=factual_summary,
        satisfied_conditions=satisfied,
        failed_conditions=failed,
        weak_conditions=weak,
        ml_interpretation=ml_interp,
        improvement_suggestions=suggestions,
        backtest_summary=bt_summary,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)

    return serialize_explanation(rec)


def serialize_explanation(rec: AIExplanationHistory) -> Dict[str, Any]:
    return {
        "id": rec.id,
        "symbol": rec.symbol,
        "final_signal_id": rec.final_signal_id,
        "decision": rec.decision,
        "provider": rec.provider,
        "model_name": rec.model_name,
        "is_llm_generated": rec.is_llm_generated,
        "explanation_text": rec.explanation_text,
        "factual_summary": rec.factual_summary,
        "satisfied_conditions": rec.satisfied_conditions or [],
        "failed_conditions": rec.failed_conditions or [],
        "weak_conditions": rec.weak_conditions or [],
        "ml_interpretation": rec.ml_interpretation,
        "improvement_suggestions": rec.improvement_suggestions or [],
        "backtest_summary": rec.backtest_summary,
        "created_at": rec.created_at.isoformat() if rec.created_at else None,
    }
