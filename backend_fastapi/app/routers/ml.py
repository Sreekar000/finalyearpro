from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import MLModelRecord, MLPrediction, User
from app.schemas import MLPredictRequest, MLTrainRequest
from app.security import get_current_user
from app.services.ml_service import (
    HAS_XGBOOST,
    predict_stock,
    serialize_ml_model,
    train_models,
)

router = APIRouter(prefix="/api/ml", tags=["Machine Learning"])


@router.get("/info")
def ml_capabilities():
    return {
        "xgboost_available": HAS_XGBOOST,
        "supported_algorithms": ["logistic_regression", "random_forest"] + (["xgboost"] if HAS_XGBOOST else []),
        "note": (
            "ML outputs are trained with chronological splits and walk-forward validation. "
            "Classification accuracy does NOT guarantee profitability; ML serves as supporting evidence only."
        ),
    }


@router.post("/train")
def train_ml_models(
    payload: MLTrainRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return train_models(
            db=db,
            symbols=payload.symbols,
            period=payload.period,
            horizon_days=payload.horizon_days,
            return_threshold_pct=payload.return_threshold_pct,
            algorithms=payload.algorithms,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"ML training failed: {exc}")


@router.get("/models")
def list_models(db: Session = Depends(get_db)):
    rows = db.query(MLModelRecord).order_by(MLModelRecord.trained_at.desc()).all()
    return {"total": len(rows), "models": [serialize_ml_model(r) for r in rows]}


@router.post("/models/{model_id}/activate")
def activate_model(
    model_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rec = db.query(MLModelRecord).filter(MLModelRecord.id == model_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="ML model not found.")
    db.query(MLModelRecord).update({MLModelRecord.is_active: False})
    rec.is_active = True
    db.commit()
    db.refresh(rec)
    return serialize_ml_model(rec)


@router.post("/predict")
def run_prediction(
    payload: MLPredictRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    res = predict_stock(db=db, symbol=payload.symbol, model_id=payload.model_id, persist=True)
    if res is None:
        raise HTTPException(
            status_code=404,
            detail="No trained ML model or insufficient historical data available for this symbol. Train a model first.",
        )
    return res


@router.get("/predictions")
def list_predictions(
    symbol: Optional[str] = None,
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    q = db.query(MLPrediction)
    if symbol:
        q = q.filter(MLPrediction.symbol == symbol.upper().replace(".NS", ""))
    rows = q.order_by(MLPrediction.predicted_at.desc()).limit(limit).all()
    return {
        "total": len(rows),
        "items": [
            {
                "id": r.id,
                "symbol": r.symbol,
                "model_name": r.model_name,
                "signal_label": r.signal_label,
                "predicted_class": r.predicted_class,
                "probability_up": r.probability_up,
                "probability_down": r.probability_down,
                "confidence": r.confidence,
                "target_definition": r.target_definition,
                "interpretation": r.interpretation,
                "predicted_at": r.predicted_at.isoformat() if r.predicted_at else None,
            }
            for r in rows
        ],
    }
