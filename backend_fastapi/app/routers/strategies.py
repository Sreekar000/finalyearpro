from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    PredefinedStrategy,
    StrategyCondition,
    StrategyEvaluationHistory,
    User,
    UserPredefinedStrategyPref,
    UserStrategy,
)
from app.schemas import (
    CombineEvaluateRequest,
    EvaluateRequest,
    PredefinedStrategyUpdateRequest,
    StrategyCreateRequest,
    StrategyUpdateRequest,
)
from app.security import get_current_user
from app.services.decision_engine import generate_decision
from app.services.market_sync import build_feature_dict, get_or_create_stock, sync_stock_full
from app.services.rule_engine import evaluate_predefined_strategy, evaluate_user_strategy

router = APIRouter(prefix="/api/strategies", tags=["Strategies & Rule Engine"])


def _serialize_custom_strategy(s: UserStrategy) -> dict:
    return {
        "id": s.id,
        "name": s.name,
        "description": s.description,
        "signal_type": s.signal_type,
        "logical_operator": s.logical_operator,
        "is_active": s.is_active,
        "apply_to_all": s.apply_to_all,
        "target_symbols": s.target_symbols or [],
        "created_at": s.created_at.isoformat() if s.created_at else None,
        "updated_at": s.updated_at.isoformat() if s.updated_at else None,
        "conditions": [
            {
                "id": c.id,
                "indicator": c.indicator,
                "operator": c.operator,
                "value": c.value,
                "compare_to_indicator": c.compare_to_indicator,
                "connector": c.connector,
                "order_index": c.order_index,
                "label": c.label,
            }
            for c in sorted(s.conditions, key=lambda x: x.order_index)
        ],
    }


# ---------- Custom Strategies CRUD ----------
@router.get("/custom")
def list_custom_strategies(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(UserStrategy)
        .filter(UserStrategy.user_id == current_user.id)
        .order_by(UserStrategy.updated_at.desc())
        .all()
    )
    return {"strategies": [_serialize_custom_strategy(s) for s in rows]}


@router.post("/custom", status_code=status.HTTP_201_CREATED)
def create_custom_strategy(
    payload: StrategyCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    strat = UserStrategy(
        user_id=current_user.id,
        name=payload.name.strip(),
        description=payload.description,
        signal_type=payload.signal_type,
        logical_operator=payload.logical_operator,
        is_active=payload.is_active,
        apply_to_all=payload.apply_to_all,
        target_symbols=[s.upper().replace(".NS", "") for s in payload.target_symbols],
    )
    db.add(strat)
    db.flush()

    for idx, c in enumerate(payload.conditions):
        db.add(
            StrategyCondition(
                strategy_id=strat.id,
                indicator=c.indicator,
                operator=c.operator,
                value=c.value,
                compare_to_indicator=c.compare_to_indicator,
                connector=c.connector,
                order_index=c.order_index or idx,
                label=c.label,
            )
        )
    db.commit()
    db.refresh(strat)
    return _serialize_custom_strategy(strat)


@router.put("/custom/{strategy_id}")
def update_custom_strategy(
    strategy_id: int,
    payload: StrategyUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    strat = (
        db.query(UserStrategy)
        .filter(UserStrategy.id == strategy_id, UserStrategy.user_id == current_user.id)
        .first()
    )
    if not strat:
        raise HTTPException(status_code=404, detail="Custom strategy not found.")

    if payload.name is not None:
        strat.name = payload.name.strip()
    if payload.description is not None:
        strat.description = payload.description
    if payload.signal_type is not None:
        strat.signal_type = payload.signal_type
    if payload.logical_operator is not None:
        strat.logical_operator = payload.logical_operator
    if payload.is_active is not None:
        strat.is_active = payload.is_active
    if payload.apply_to_all is not None:
        strat.apply_to_all = payload.apply_to_all
    if payload.target_symbols is not None:
        strat.target_symbols = [s.upper().replace(".NS", "") for s in payload.target_symbols]
    if payload.conditions is not None:
        db.query(StrategyCondition).filter(StrategyCondition.strategy_id == strat.id).delete()
        for idx, c in enumerate(payload.conditions):
            db.add(
                StrategyCondition(
                    strategy_id=strat.id,
                    indicator=c.indicator,
                    operator=c.operator,
                    value=c.value,
                    compare_to_indicator=c.compare_to_indicator,
                    connector=c.connector,
                    order_index=c.order_index or idx,
                    label=c.label,
                )
            )
    db.commit()
    db.refresh(strat)
    return _serialize_custom_strategy(strat)


@router.delete("/custom/{strategy_id}")
def delete_custom_strategy(
    strategy_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    strat = (
        db.query(UserStrategy)
        .filter(UserStrategy.id == strategy_id, UserStrategy.user_id == current_user.id)
        .first()
    )
    if not strat:
        raise HTTPException(status_code=404, detail="Custom strategy not found.")
    db.delete(strat)
    db.commit()
    return {"deleted": True, "id": strategy_id}


# ---------- Predefined Strategies ----------
@router.get("/predefined")
def list_predefined_strategies(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    strats = db.query(PredefinedStrategy).order_by(PredefinedStrategy.id.asc()).all()
    prefs = {
        p.strategy_id: p
        for p in db.query(UserPredefinedStrategyPref)
        .filter(UserPredefinedStrategyPref.user_id == current_user.id)
        .all()
    }
    output = []
    for s in strats:
        pref = prefs.get(s.id)
        output.append(
            {
                "id": s.id,
                "code": s.code,
                "name": s.name,
                "category": s.category,
                "description": s.description,
                "purpose": s.purpose,
                "default_signal": s.default_signal,
                "logical_operator": pref.custom_logical_operator if (pref and pref.custom_logical_operator) else s.logical_operator,
                "conditions_json": pref.custom_conditions_json if (pref and pref.custom_conditions_json) else s.conditions_json,
                "sell_conditions_json": s.sell_conditions_json or [],
                "is_enabled": pref.is_enabled if pref is not None else s.is_enabled,
                "is_customized": bool(pref and (pref.custom_conditions_json or pref.custom_logical_operator)),
            }
        )
    return {"strategies": output}


@router.put("/predefined/{code}")
def update_predefined_strategy(
    code: str,
    payload: PredefinedStrategyUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    strat = db.query(PredefinedStrategy).filter(PredefinedStrategy.code == code).first()
    if not strat:
        raise HTTPException(status_code=404, detail="Predefined strategy not found.")

    pref = (
        db.query(UserPredefinedStrategyPref)
        .filter(UserPredefinedStrategyPref.user_id == current_user.id, UserPredefinedStrategyPref.strategy_id == strat.id)
        .first()
    )
    if not pref:
        pref = UserPredefinedStrategyPref(user_id=current_user.id, strategy_id=strat.id, is_enabled=strat.is_enabled)
        db.add(pref)

    if payload.is_enabled is not None:
        pref.is_enabled = payload.is_enabled
    if payload.conditions_json is not None:
        pref.custom_conditions_json = payload.conditions_json
    if payload.logical_operator is not None:
        pref.custom_logical_operator = payload.logical_operator
    db.commit()
    return {"updated": True, "code": code, "is_enabled": pref.is_enabled}


@router.post("/predefined/{code}/reset")
def reset_predefined_strategy(
    code: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    strat = db.query(PredefinedStrategy).filter(PredefinedStrategy.code == code).first()
    if not strat:
        raise HTTPException(status_code=404, detail="Predefined strategy not found.")
    db.query(UserPredefinedStrategyPref).filter(
        UserPredefinedStrategyPref.user_id == current_user.id,
        UserPredefinedStrategyPref.strategy_id == strat.id,
    ).delete()
    db.commit()
    return {"reset": True, "code": code}


# ---------- Rule Evaluation ----------
@router.post("/evaluate")
def evaluate_stock(
    payload: EvaluateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stock = get_or_create_stock(db, payload.symbol)
    if payload.refresh_data:
        sync_stock_full(db, stock.symbol, period="2y", force_refresh=True)
    features, source, ts = build_feature_dict(db, stock, refresh_if_missing=True)

    results = []
    if payload.strategy_type in ("custom", "all"):
        q = db.query(UserStrategy).filter(UserStrategy.user_id == current_user.id, UserStrategy.is_active.is_(True))
        if payload.strategy_id is not None:
            q = q.filter(UserStrategy.id == payload.strategy_id)
        for s in q.all():
            results.append(evaluate_user_strategy(db, s, stock, features, source, ts, persist=True))

    if payload.strategy_type in ("predefined", "all"):
        q = db.query(PredefinedStrategy)
        if payload.predefined_code:
            q = q.filter(PredefinedStrategy.code == payload.predefined_code)
        prefs = {
            p.strategy_id: p
            for p in db.query(UserPredefinedStrategyPref)
            .filter(UserPredefinedStrategyPref.user_id == current_user.id)
            .all()
        }
        for ps in q.all():
            pref = prefs.get(ps.id)
            enabled = pref.is_enabled if pref is not None else ps.is_enabled
            if payload.predefined_code or enabled:
                results.append(
                    evaluate_predefined_strategy(
                        db, ps, stock, features, user_id=current_user.id, pref=pref,
                        data_source=source, data_timestamp=ts, persist=True,
                    )
                )

    return {
        "symbol": stock.symbol,
        "data_source": source,
        "data_timestamp": ts.isoformat() if ts else None,
        "indicators_snapshot": features,
        "evaluations": results,
    }


@router.post("/combine")
def combine_and_evaluate(
    payload: CombineEvaluateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    outputs = []
    for sym in payload.symbols[:20]:
        outputs.append(
            generate_decision(
                db,
                sym,
                user=current_user,
                include_ml=payload.include_ml,
                refresh_data=payload.refresh_data,
                persist=True,
            )
        )
    return {"results": outputs}


@router.get("/history")
def evaluation_history(
    symbol: Optional[str] = None,
    strategy_type: Optional[str] = None,
    signal: Optional[str] = None,
    limit: int = Query(100, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(StrategyEvaluationHistory)
    if symbol:
        q = q.filter(StrategyEvaluationHistory.symbol == symbol.upper().replace(".NS", ""))
    if strategy_type:
        q = q.filter(StrategyEvaluationHistory.strategy_type == strategy_type)
    if signal:
        q = q.filter(StrategyEvaluationHistory.signal == signal.upper())
    rows = q.order_by(StrategyEvaluationHistory.evaluated_at.desc()).limit(limit).all()
    return {
        "total": len(rows),
        "items": [
            {
                "id": r.id,
                "symbol": r.symbol,
                "strategy_type": r.strategy_type,
                "strategy_name": r.strategy_name,
                "signal": r.signal,
                "conditions_passed": r.conditions_passed,
                "conditions_total": r.conditions_total,
                "condition_results": r.condition_results,
                "missing_indicators": r.missing_indicators,
                "data_source": r.data_source,
                "evaluated_at": r.evaluated_at.isoformat() if r.evaluated_at else None,
            }
            for r in rows
        ],
    }
