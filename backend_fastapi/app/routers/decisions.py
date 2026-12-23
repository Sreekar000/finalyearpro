from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    AIExplanationHistory,
    BacktestResult,
    FinalSignal,
    FundamentalData,
    Stock,
    StrategyEvaluationHistory,
    User,
)
from app.schemas import DecisionRequest, ExplanationRequest
from app.security import get_current_user
from app.services.ai_explainer import generate_explanation, serialize_explanation
from app.services.decision_engine import generate_decision
from app.services.scheduler import evaluate_alerts_for_symbol

router = APIRouter(tags=["Decision Engine, Explanations & Dashboard"])


class BatchScanRequest(BaseModel):
    symbols: List[str] = Field(..., min_length=1, max_length=25)
    include_ml: bool = True
    generate_explanations: bool = False


def _serialize_signal(r: FinalSignal) -> dict:
    return {
        "id": r.id,
        "symbol": r.symbol,
        "final_decision": r.final_decision,
        "confidence_score": r.confidence_score,
        "agreement_level": r.agreement_level,
        "user_rules_signal": r.user_rules_signal,
        "predefined_signal": r.predefined_signal,
        "ml_signal": r.ml_signal,
        "strategy_breakdown": r.strategy_breakdown or [],
        "ml_summary": r.ml_summary,
        "reasons": r.reasons or [],
        "warnings": r.warnings or [],
        "conflict_rule_applied": r.conflict_rule_applied,
        "data_source": r.data_source,
        "data_timestamp": r.data_timestamp.isoformat() if r.data_timestamp else None,
        "generated_at": r.generated_at.isoformat() if r.generated_at else None,
    }


@router.post("/api/decisions/analyze")
def analyze_stock_decision(
    payload: DecisionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    decision = generate_decision(
        db=db,
        symbol=payload.symbol,
        user=current_user,
        conflict_resolution_mode=payload.conflict_resolution_mode,
        include_ml=payload.include_ml,
        refresh_data=payload.refresh_data,
        persist=True,
    )
    if decision.get("signal_id"):
        sig_rec = db.query(FinalSignal).filter(FinalSignal.id == decision["signal_id"]).first()
        if sig_rec:
            evaluate_alerts_for_symbol(db, sig_rec.symbol, latest_signal=sig_rec.final_decision)
            if payload.generate_explanation:
                exp = generate_explanation(db, sig_rec, user_id=current_user.id, use_llm=True)
                decision["explanation"] = exp
    return decision


@router.post("/api/decisions/batch-scan")
def batch_scan_stocks(
    payload: BatchScanRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    results = []
    for sym in payload.symbols[:25]:
        try:
            d = generate_decision(db, sym, user=current_user, include_ml=payload.include_ml, persist=True)
            if payload.generate_explanations and d.get("signal_id"):
                sig_rec = db.query(FinalSignal).filter(FinalSignal.id == d["signal_id"]).first()
                if sig_rec:
                    d["explanation"] = generate_explanation(db, sig_rec, user_id=current_user.id, use_llm=True)
            results.append(d)
        except Exception as exc:
            results.append({"symbol": sym.upper(), "final_decision": "INSUFFICIENT_DATA", "warnings": [str(exc)]})
    return {"scanned": len(results), "results": results}


@router.get("/api/decisions/signals")
def list_final_signals(
    decision: Optional[str] = None,
    symbol: Optional[str] = None,
    latest_per_symbol: bool = True,
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    if latest_per_symbol:
        sub = db.query(FinalSignal.symbol, func.max(FinalSignal.id).label("max_id")).group_by(FinalSignal.symbol).subquery()
        q = db.query(FinalSignal).join(sub, FinalSignal.id == sub.c.max_id)
    else:
        q = db.query(FinalSignal)
    if decision:
        q = q.filter(FinalSignal.final_decision == decision.upper())
    if symbol:
        q = q.filter(FinalSignal.symbol == symbol.upper().replace(".NS", ""))
    rows = q.order_by(FinalSignal.generated_at.desc()).limit(limit).all()
    return {"total": len(rows), "items": [_serialize_signal(r) for r in rows]}


@router.get("/api/decisions/signals/{signal_id}")
def get_final_signal(signal_id: int, db: Session = Depends(get_db)):
    rec = db.query(FinalSignal).filter(FinalSignal.id == signal_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Signal not found.")
    return _serialize_signal(rec)


@router.post("/api/explanations/generate")
def create_ai_explanation(
    payload: ExplanationRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sig_rec = None
    if payload.final_signal_id:
        sig_rec = db.query(FinalSignal).filter(FinalSignal.id == payload.final_signal_id).first()
    if not sig_rec:
        sym = payload.symbol.upper().replace(".NS", "")
        sig_rec = (
            db.query(FinalSignal)
            .filter(FinalSignal.symbol == sym)
            .order_by(FinalSignal.generated_at.desc())
            .first()
        )
    if not sig_rec:
        # Generate a real decision first so explanation is grounded in real outputs
        d = generate_decision(db, payload.symbol, user=current_user, include_ml=True, persist=True)
        sig_rec = db.query(FinalSignal).filter(FinalSignal.id == d["signal_id"]).first()
    if not sig_rec:
        raise HTTPException(status_code=404, detail="Unable to build decision output for explanation.")

    return generate_explanation(db, sig_rec, user_id=current_user.id, use_llm=payload.use_llm)


@router.get("/api/explanations/history")
def list_explanations(
    symbol: Optional[str] = None,
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    q = db.query(AIExplanationHistory)
    if symbol:
        q = q.filter(AIExplanationHistory.symbol == symbol.upper().replace(".NS", ""))
    rows = q.order_by(AIExplanationHistory.created_at.desc()).limit(limit).all()
    return {"total": len(rows), "items": [serialize_explanation(r) for r in rows]}


@router.get("/api/dashboard/overview")
def dashboard_overview(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    total_stocks = db.query(func.count(Stock.id)).filter(Stock.is_active.is_(True)).scalar() or 0
    stocks_with_data = db.query(func.count(func.distinct(FundamentalData.stock_id))).scalar() or 0
    stocks_evaluated = db.query(func.count(func.distinct(FinalSignal.symbol))).scalar() or 0

    # Latest signal per symbol counts
    sub = db.query(FinalSignal.symbol, func.max(FinalSignal.id).label("max_id")).group_by(FinalSignal.symbol).subquery()
    latest_sigs = db.query(FinalSignal).join(sub, FinalSignal.id == sub.c.max_id).all()
    buy_count = sum(1 for s in latest_sigs if s.final_decision == "BUY")
    sell_count = sum(1 for s in latest_sigs if s.final_decision == "SELL")
    hold_count = sum(1 for s in latest_sigs if s.final_decision == "HOLD")
    insufficient_count = sum(1 for s in latest_sigs if s.final_decision == "INSUFFICIENT_DATA")

    # Recently updated stocks with fundamentals
    fsub = (
        db.query(FundamentalData.stock_id, func.max(FundamentalData.as_of_date).label("max_dt"))
        .group_by(FundamentalData.stock_id)
        .subquery()
    )
    recent_rows = (
        db.query(Stock, FundamentalData)
        .join(fsub, Stock.id == fsub.c.stock_id)
        .join(FundamentalData, (FundamentalData.stock_id == fsub.c.stock_id) & (FundamentalData.as_of_date == fsub.c.max_dt))
        .order_by(FundamentalData.fetched_at.desc())
        .limit(8)
        .all()
    )
    sig_map = {s.symbol: s.final_decision for s in latest_sigs}
    recently_updated = [
        {
            "symbol": st.symbol,
            "company_name": st.company_name,
            "sector": st.sector,
            "current_price": fn.current_price,
            "return_1d": fn.return_1d,
            "pe_ratio": fn.pe_ratio,
            "roe": fn.roe,
            "rsi_14": fn.rsi_14,
            "data_source": fn.data_source,
            "fetched_at": fn.fetched_at.isoformat() if fn.fetched_at else None,
            "latest_signal": sig_map.get(st.symbol),
        }
        for st, fn in recent_rows
    ]

    # Top backtested strategies
    bt_rows = (
        db.query(
            BacktestResult.strategy_name,
            func.count(BacktestResult.id).label("runs"),
            func.avg(BacktestResult.total_return_pct).label("avg_return"),
            func.avg(BacktestResult.sharpe_ratio).label("avg_sharpe"),
            func.avg(BacktestResult.win_rate_pct).label("avg_win_rate"),
        )
        .group_by(BacktestResult.strategy_name)
        .order_by(func.avg(BacktestResult.total_return_pct).desc())
        .limit(5)
        .all()
    )
    top_strategies = [
        {
            "strategy_name": r.strategy_name,
            "runs": int(r.runs),
            "avg_return_pct": round(float(r.avg_return or 0), 2),
            "avg_sharpe": round(float(r.avg_sharpe or 0), 2) if r.avg_sharpe is not None else None,
            "avg_win_rate_pct": round(float(r.avg_win_rate or 0), 2) if r.avg_win_rate is not None else None,
        }
        for r in bt_rows
    ]

    # Recent AI explanations
    exps = db.query(AIExplanationHistory).order_by(AIExplanationHistory.created_at.desc()).limit(5).all()
    recent_explanations = [serialize_explanation(e) for e in exps]

    total_evaluations = db.query(func.count(StrategyEvaluationHistory.id)).scalar() or 0

    return {
        "metrics": {
            "total_stocks_covered": total_stocks,
            "stocks_with_fundamentals": stocks_with_data,
            "stocks_evaluated": stocks_evaluated,
            "total_evaluations": total_evaluations,
            "buy_signals": buy_count,
            "sell_signals": sell_count,
            "hold_signals": hold_count,
            "insufficient_data_signals": insufficient_count,
        },
        "recently_updated": recently_updated,
        "top_strategies": top_strategies,
        "recent_explanations": recent_explanations,
        "signal_distribution": [
            {"name": "BUY", "value": buy_count, "color": "#10b981"},
            {"name": "SELL", "value": sell_count, "color": "#ef4444"},
            {"name": "HOLD", "value": hold_count, "color": "#f59e0b"},
            {"name": "INSUFFICIENT", "value": insufficient_count, "color": "#64748b"},
        ],
    }
