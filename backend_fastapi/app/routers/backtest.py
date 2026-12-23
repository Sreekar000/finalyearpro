from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import BacktestResult, User
from app.schemas import BacktestRequest
from app.security import get_current_user
from app.services.backtester import run_backtest, serialize_backtest

router = APIRouter(prefix="/api/backtest", tags=["Historical Backtesting"])


@router.post("/run")
def execute_backtest(
    payload: BacktestRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return run_backtest(
            db=db,
            symbol=payload.symbol,
            strategy_type=payload.strategy_type,
            strategy_id=payload.strategy_id,
            predefined_code=payload.predefined_code,
            start_date=payload.start_date,
            end_date=payload.end_date,
            initial_capital=payload.initial_capital,
            brokerage_pct=payload.brokerage_pct,
            tax_pct=payload.tax_pct,
            slippage_pct=payload.slippage_pct,
            benchmark_symbol=payload.benchmark_symbol,
            user_id=current_user.id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Backtest execution failed: {exc}")


@router.get("/results")
def list_backtest_results(
    symbol: Optional[str] = None,
    limit: int = Query(50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(BacktestResult)
    if symbol:
        q = q.filter(BacktestResult.symbol == symbol.upper().replace(".NS", ""))
    rows = q.order_by(BacktestResult.created_at.desc()).limit(limit).all()
    items = []
    for r in rows:
        d = serialize_backtest(r)
        # Omit large equity_curve arrays in list view for snappy payload
        d.pop("equity_curve", None)
        d.pop("trades", None)
        items.append(d)
    return {"total": len(items), "items": items}


@router.get("/results/{backtest_id}")
def get_backtest_result(
    backtest_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rec = db.query(BacktestResult).filter(BacktestResult.id == backtest_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Backtest result not found.")
    return serialize_backtest(rec)


@router.delete("/results/{backtest_id}")
def delete_backtest_result(
    backtest_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rec = db.query(BacktestResult).filter(BacktestResult.id == backtest_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Backtest result not found.")
    db.delete(rec)
    db.commit()
    return {"deleted": True, "id": backtest_id}


@router.get("/top-strategies")
def top_performing_strategies(limit: int = Query(10, ge=1, le=25), db: Session = Depends(get_db)):
    rows = (
        db.query(
            BacktestResult.strategy_name,
            BacktestResult.strategy_type,
            func.count(BacktestResult.id).label("runs"),
            func.avg(BacktestResult.total_return_pct).label("avg_return"),
            func.avg(BacktestResult.sharpe_ratio).label("avg_sharpe"),
            func.avg(BacktestResult.win_rate_pct).label("avg_win_rate"),
            func.avg(BacktestResult.max_drawdown_pct).label("avg_drawdown"),
        )
        .group_by(BacktestResult.strategy_name, BacktestResult.strategy_type)
        .order_by(func.avg(BacktestResult.total_return_pct).desc())
        .limit(limit)
        .all()
    )
    return {
        "strategies": [
            {
                "strategy_name": r.strategy_name,
                "strategy_type": r.strategy_type,
                "runs": int(r.runs),
                "avg_return_pct": round(float(r.avg_return or 0), 2),
                "avg_sharpe": round(float(r.avg_sharpe or 0), 2) if r.avg_sharpe is not None else None,
                "avg_win_rate_pct": round(float(r.avg_win_rate or 0), 2) if r.avg_win_rate is not None else None,
                "avg_drawdown_pct": round(float(r.avg_drawdown or 0), 2) if r.avg_drawdown is not None else None,
            }
            for r in rows
        ]
    }
