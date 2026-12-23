from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.models import (
    FinalSignal,
    PredefinedStrategy,
    User,
    UserPredefinedStrategyPref,
    UserStrategy,
)
from app.services.market_sync import build_feature_dict, get_or_create_stock, sync_stock_full
from app.services.ml_service import predict_stock
from app.services.rule_engine import evaluate_predefined_strategy, evaluate_user_strategy


def _signal_to_score(sig: Optional[str]) -> Optional[float]:
    if sig in ("BUY", "Positive"):
        return 1.0
    if sig in ("SELL", "Negative"):
        return -1.0
    if sig in ("HOLD", "Neutral"):
        return 0.0
    return None


def _aggregate_group_signal(signals: List[str]) -> Optional[str]:
    valid = [s for s in signals if s in ("BUY", "SELL", "HOLD")]
    if not valid:
        return None
    buys = valid.count("BUY")
    sells = valid.count("SELL")
    if buys > sells and buys >= len(valid) / 2.0:
        return "BUY"
    if sells > buys and sells >= len(valid) / 2.0:
        return "SELL"
    return "HOLD"


def generate_decision(
    db: Session,
    symbol: str,
    user: Optional[User] = None,
    conflict_resolution_mode: Optional[str] = None,
    include_ml: bool = True,
    refresh_data: bool = False,
    persist: bool = True,
) -> Dict[str, Any]:
    """
    Central Decision-Support Engine.
    Combines:
      1. Custom User Rules
      2. Enabled Predefined Strategies
      3. Supporting ML Output (never silently overrides rule-based signals!)
    With transparent, configurable conflict resolution.
    """
    stock = get_or_create_stock(db, symbol)
    if refresh_data:
        sync_stock_full(db, stock.symbol, period="2y", force_refresh=True)

    features, data_source, data_ts = build_feature_dict(db, stock, refresh_if_missing=True)
    mode = conflict_resolution_mode or (user.conflict_resolution_mode if user else "conservative")
    w_user = user.user_rule_weight if user else 0.45
    w_pred = user.predefined_strategy_weight if user else 0.30
    w_ml = user.ml_weight if user else 0.25

    warnings: List[str] = []
    if not features:
        warnings.append(f"No live market data available for {stock.symbol}. Returning INSUFFICIENT_DATA.")

    # 1) Custom User Strategies
    custom_results: List[Dict[str, Any]] = []
    if user:
        user_strats = (
            db.query(UserStrategy)
            .filter(UserStrategy.user_id == user.id, UserStrategy.is_active.is_(True))
            .all()
        )
        for s in user_strats:
            if not s.apply_to_all and s.target_symbols:
                targets = [t.upper().replace(".NS", "") for t in s.target_symbols]
                if stock.symbol not in targets:
                    continue
            res = evaluate_user_strategy(db, s, stock, features, data_source, data_ts, persist=persist)
            custom_results.append(res)
            if res["missing_indicators"]:
                warnings.append(f"{s.name}: missing {', '.join(res['missing_indicators'])}")

    # 2) Predefined Strategies
    predef_results: List[Dict[str, Any]] = []
    predef_strats = db.query(PredefinedStrategy).all()
    pref_map: Dict[int, UserPredefinedStrategyPref] = {}
    if user:
        prefs = db.query(UserPredefinedStrategyPref).filter(UserPredefinedStrategyPref.user_id == user.id).all()
        pref_map = {p.strategy_id: p for p in prefs}

    for ps in predef_strats:
        pref = pref_map.get(ps.id)
        enabled = pref.is_enabled if pref is not None else ps.is_enabled
        if not enabled:
            continue
        res = evaluate_predefined_strategy(
            db, ps, stock, features, user_id=user.id if user else None, pref=pref,
            data_source=data_source, data_timestamp=data_ts, persist=persist,
        )
        predef_results.append(res)
        if res["missing_indicators"]:
            warnings.append(f"{ps.name}: missing {', '.join(res['missing_indicators'])}")

    # 3) ML Supporting Evidence
    ml_output = None
    ml_signal = None
    if include_ml:
        try:
            ml_output = predict_stock(db, stock.symbol, feature_override=features, persist=persist)
            if ml_output:
                ml_signal = ml_output["signal_label"]
        except Exception as exc:
            warnings.append(f"ML supporting model unavailable: {exc}")

    # Summarize groups
    user_rules_sig = _aggregate_group_signal([r["signal"] for r in custom_results])
    predef_sig = _aggregate_group_signal([r["signal"] for r in predef_results])

    all_strategy_signals = [r["signal"] for r in (custom_results + predef_results)]
    valid_rule_signals = [s for s in all_strategy_signals if s in ("BUY", "SELL", "HOLD")]

    if not valid_rule_signals:
        final_decision = "INSUFFICIENT_DATA"
        agreement_level = "Insufficient Data"
        confidence_score = 0.0
        reasons = ["Insufficient market or fundamental data to evaluate configured strategies."]
    else:
        buy_votes = valid_rule_signals.count("BUY")
        sell_votes = valid_rule_signals.count("SELL")
        hold_votes = valid_rule_signals.count("HOLD")
        total_votes = len(valid_rule_signals)

        # Agreement assessment
        ml_dir = _signal_to_score(ml_signal)
        has_buy = buy_votes > 0 or user_rules_sig == "BUY"
        has_sell = sell_votes > 0 or user_rules_sig == "SELL"
        if (has_buy and has_sell) or (user_rules_sig == "BUY" and (predef_sig == "SELL" or ml_signal == "Negative")) or (user_rules_sig == "SELL" and (predef_sig == "BUY" or ml_signal == "Positive")):
            agreement_level = "Conflicted"
        elif (buy_votes == total_votes and ml_dir in (None, 1.0)) or (sell_votes == total_votes and ml_dir in (None, -1.0)):
            agreement_level = "Strong Agreement"
        elif (buy_votes > 0 and sell_votes == 0 and hold_votes > 0) or (sell_votes > 0 and buy_votes == 0 and hold_votes > 0):
            agreement_level = "Partial Agreement"
        else:
            agreement_level = "Neutral"

        # Apply configurable conflict resolution rule
        reasons = []
        if mode == "rules_first":
            if user_rules_sig in ("BUY", "SELL"):
                final_decision = user_rules_sig
                reasons.append(f"Rules-first mode prioritized user rules ({user_rules_sig}).")
            else:
                final_decision = predef_sig or "HOLD"
                reasons.append(f"No decisive user rule signal; fell back to predefined strategies ({final_decision}).")
        elif mode == "consensus":
            if buy_votes > sell_votes and buy_votes > hold_votes and ml_signal != "Negative":
                final_decision = "BUY"
            elif sell_votes > buy_votes and sell_votes > hold_votes and ml_signal != "Positive":
                final_decision = "SELL"
            else:
                final_decision = "HOLD"
            reasons.append(f"Consensus mode: BUY={buy_votes}, SELL={sell_votes}, HOLD={hold_votes}, ML={ml_signal or 'N/A'}.")
        elif mode == "weighted":
            # ML provides weighted supporting evidence, capped so it never silently flips a clear BUY vs SELL rule consensus alone
            score = 0.0
            total_w = 0.0
            u_sc = _signal_to_score(user_rules_sig)
            p_sc = _signal_to_score(predef_sig)
            if u_sc is not None:
                score += u_sc * w_user
                total_w += w_user
            if p_sc is not None:
                score += p_sc * w_pred
                total_w += w_pred
            if ml_dir is not None:
                # Supporting influence capped at 0.35 weight share
                eff_ml_w = min(w_ml, 0.35)
                score += ml_dir * eff_ml_w
                total_w += eff_ml_w
            norm_score = score / total_w if total_w > 0 else 0.0
            if norm_score >= 0.30:
                final_decision = "BUY"
            elif norm_score <= -0.30:
                final_decision = "SELL"
            else:
                final_decision = "HOLD"
            reasons.append(f"Weighted score {norm_score:.2f} (User={user_rules_sig or 'N/A'}, Predefined={predef_sig or 'N/A'}, ML={ml_signal or 'N/A'}).")
        else:
            # Conservative default: conflict -> HOLD
            if user_rules_sig == "BUY" and (predef_sig == "SELL" or ml_signal == "Negative"):
                final_decision = "HOLD"
                reasons.append("Conflict detected: User Rules signaled BUY while Predefined or ML signaled negative/SELL — conservative rule sets HOLD.")
            elif user_rules_sig == "SELL" and (predef_sig == "BUY" or ml_signal == "Positive"):
                final_decision = "HOLD"
                reasons.append("Conflict detected: User Rules signaled SELL while Predefined or ML signaled positive/BUY — conservative rule sets HOLD.")
            elif user_rules_sig in ("BUY", "SELL"):
                final_decision = user_rules_sig
                reasons.append(f"User Rules signaled {user_rules_sig} without opposing strategy or ML conflict.")
            elif buy_votes >= 2 and sell_votes == 0 and ml_signal != "Negative":
                final_decision = "BUY"
                reasons.append(f"{buy_votes}/{total_votes} strategies signaled BUY with zero SELL signals.")
            elif sell_votes >= 2 and buy_votes == 0 and ml_signal != "Positive":
                final_decision = "SELL"
                reasons.append(f"{sell_votes}/{total_votes} strategies signaled SELL with zero BUY signals.")
            else:
                final_decision = "HOLD"
                reasons.append(f"Mixed or neutral signals (BUY={buy_votes}, SELL={sell_votes}, HOLD={hold_votes}); conservative stance is HOLD.")

        # Ensure ML NEVER silently overrides explicit unanimous rule consensus
        if sell_votes == 0 and buy_votes == total_votes and final_decision == "SELL":
            final_decision = "HOLD"
            reasons.append("Guardrail: ML cannot override unanimous BUY strategy rules.")
        if buy_votes == 0 and sell_votes == total_votes and final_decision == "BUY":
            final_decision = "HOLD"
            reasons.append("Guardrail: ML cannot override unanimous SELL strategy rules.")

        max_side = max(buy_votes, sell_votes, hold_votes)
        base_conf = (max_side / total_votes) * 75.0
        if ml_output and (
            (final_decision == "BUY" and ml_signal == "Positive")
            or (final_decision == "SELL" and ml_signal == "Negative")
            or (final_decision == "HOLD" and ml_signal == "Neutral")
        ):
            base_conf += 20.0 * (ml_output["confidence"] / 100.0)
        elif agreement_level == "Conflicted":
            base_conf *= 0.65
        confidence_score = round(min(max(base_conf, 0.0), 99.0), 1)

        if custom_results:
            reasons.append(f"User custom strategies evaluated: {len(custom_results)} (aggregate: {user_rules_sig or 'INSUFFICIENT_DATA'}).")
        reasons.append(f"Predefined strategies evaluated: {len(predef_results)} (BUY={buy_votes}, SELL={sell_votes}, HOLD={hold_votes}).")
        if ml_output:
            reasons.append(f"ML supporting model ({ml_output['model_name']}): {ml_signal} ({ml_output['probability_up']*100:.1f}% up probability).")

    # Deduplicate warnings
    warnings = list(dict.fromkeys(warnings))
    breakdown = custom_results + predef_results

    sig_record = None
    if persist:
        sig_record = FinalSignal(
            stock_id=stock.id,
            user_id=user.id if user else None,
            symbol=stock.symbol,
            final_decision=final_decision,
            confidence_score=confidence_score,
            agreement_level=agreement_level,
            user_rules_signal=user_rules_sig,
            predefined_signal=predef_sig,
            ml_signal=ml_signal,
            strategy_breakdown=breakdown,
            ml_summary=ml_output,
            reasons=reasons,
            warnings=warnings,
            conflict_rule_applied=mode,
            data_source=data_source,
            data_timestamp=data_ts,
            generated_at=datetime.now(timezone.utc),
        )
        db.add(sig_record)
        db.commit()
        db.refresh(sig_record)

    return {
        "signal_id": sig_record.id if sig_record else None,
        "symbol": stock.symbol,
        "company_name": stock.company_name,
        "final_decision": final_decision,
        "confidence_score": confidence_score,
        "agreement_level": agreement_level,
        "user_rules_signal": user_rules_sig,
        "predefined_signal": predef_sig,
        "ml_signal": ml_signal,
        "strategy_breakdown": breakdown,
        "ml_summary": ml_output,
        "reasons": reasons,
        "warnings": warnings,
        "conflict_rule_applied": mode,
        "data_source": data_source,
        "data_timestamp": data_ts.isoformat() if data_ts else None,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "disclaimer": "Decision-support output only. This system does not guarantee stock price movements or investment returns.",
    }
