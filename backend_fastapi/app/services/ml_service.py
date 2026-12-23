import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_score, recall_score
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sqlalchemy.orm import Session

try:
    from xgboost import XGBClassifier
    HAS_XGBOOST = True
except Exception:
    HAS_XGBOOST = False

from app.config import settings
from app.models import MLModelRecord, MLPrediction, Stock
from app.services.indicators import compute_indicators_df
from app.services.market_sync import get_history_dataframe, get_latest_fundamental, get_or_create_stock, sync_stock_full, sync_stock_history

logger = logging.getLogger(__name__)

FEATURE_COLUMNS = [
    "return_1d",
    "return_1w",
    "return_1m",
    "rsi_14",
    "macd",
    "macd_signal",
    "macd_hist",
    "price_vs_sma20_pct",
    "price_vs_sma50_pct",
    "price_vs_sma200_pct",
    "bb_position",
    "volume_change_pct",
    "volume_ratio",
    "volatility_20d",
    "pe_ratio",
    "roe",
]

DEFAULT_TRAINING_UNIVERSE = [
    "RELIANCE", "TCS", "HDFCBANK", "ICICIBANK", "INFY",
    "ITC", "LT", "SBIN", "BHARTIARTL", "HINDUNILVR",
]


def _build_training_dataset(
    db: Session,
    symbols: List[str],
    period: str,
    horizon_days: int,
    return_threshold_pct: float,
) -> pd.DataFrame:
    frames: List[pd.DataFrame] = []
    for sym in symbols:
        stock, bar_count, _ = sync_stock_history(db, sym, period=period)
        if bar_count < 80:
            continue
        df = get_history_dataframe(db, stock)
        if df.empty or len(df) < 80:
            continue
        ind = compute_indicators_df(df)

        # Attach latest fundamentals (where available) — documented as static snapshot
        fund = get_latest_fundamental(db, stock)
        if fund is None:
            try:
                fund = sync_stock_full(db, stock.symbol, period=period)
            except Exception:
                fund = None
        ind["pe_ratio"] = float(fund.pe_ratio) if (fund and fund.pe_ratio is not None) else np.nan
        ind["roe"] = float(fund.roe) if (fund and fund.roe is not None) else np.nan

        # Explicit target definition: future N-session return > threshold%
        future_ret = ((ind["close"].shift(-horizon_days) - ind["close"]) / ind["close"]) * 100.0
        ind["target"] = (future_ret > return_threshold_pct).astype(float)
        ind.loc[future_ret.isna(), "target"] = np.nan
        ind["symbol"] = stock.symbol

        # Drop rows without target or with all-NaN technical core features
        valid = ind.dropna(subset=["target", "rsi_14", "return_1w", "volatility_20d"])
        if len(valid) >= 30:
            frames.append(valid[["trade_date", "symbol"] + FEATURE_COLUMNS + ["target"]])

    if not frames:
        raise ValueError("Unable to construct ML training dataset from live market data (insufficient history).")

    combined = pd.concat(frames, ignore_index=True)
    # Chronological sorting across all symbols prevents temporal leakage!
    combined = combined.sort_values(["trade_date", "symbol"]).reset_index(drop=True)
    return combined


def _make_pipeline(algorithm: str) -> Pipeline:
    if algorithm == "logistic_regression":
        return Pipeline([
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
            ("clf", LogisticRegression(max_iter=1000, class_weight="balanced", random_state=42)),
        ])
    if algorithm == "random_forest":
        return Pipeline([
            ("imputer", SimpleImputer(strategy="median")),
            ("clf", RandomForestClassifier(
                n_estimators=200,
                max_depth=6,
                min_samples_leaf=8,
                class_weight="balanced",
                random_state=42,
                n_jobs=-1,
            )),
        ])
    if algorithm == "xgboost":
        if not HAS_XGBOOST:
            raise ValueError("XGBoost is not installed in this environment.")
        return Pipeline([
            ("imputer", SimpleImputer(strategy="median")),
            ("clf", XGBClassifier(
                n_estimators=180,
                max_depth=4,
                learning_rate=0.05,
                subsample=0.85,
                colsample_bytree=0.85,
                eval_metric="logloss",
                random_state=42,
                n_jobs=2,
            )),
        ])
    raise ValueError(f"Unsupported ML algorithm: {algorithm}")


def _metrics_dict(y_true, y_pred) -> Dict[str, Any]:
    return {
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1_score": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
    }


def _extract_feature_importances(pipe: Pipeline, columns: List[str]) -> List[Dict[str, Any]]:
    clf = pipe.named_steps["clf"]
    if hasattr(clf, "feature_importances_"):
        raw = clf.feature_importances_
    elif hasattr(clf, "coef_"):
        raw = np.abs(clf.coef_[0])
    else:
        return []
    total = float(np.sum(raw)) or 1.0
    items = [
        {"feature": col, "importance": round(float(val / total), 4)}
        for col, val in zip(columns, raw)
    ]
    return sorted(items, key=lambda x: x["importance"], reverse=True)


def train_models(
    db: Session,
    symbols: Optional[List[str]] = None,
    period: str = "2y",
    horizon_days: int = 5,
    return_threshold_pct: float = 2.0,
    algorithms: Optional[List[str]] = None,
) -> Dict[str, Any]:
    train_symbols = symbols if symbols else DEFAULT_TRAINING_UNIVERSE
    algos = algorithms or ["logistic_regression", "random_forest"] + (["xgboost"] if HAS_XGBOOST else [])

    dataset = _build_training_dataset(db, train_symbols, period, horizon_days, return_threshold_pct)
    X = dataset[FEATURE_COLUMNS].replace([np.inf, -np.inf], np.nan)
    y = dataset["target"].astype(int).values

    # Chronological 80/20 split (NO random shuffling!)
    split_idx = int(len(dataset) * 0.8)
    X_train, X_test = X.iloc[:split_idx], X.iloc[split_idx:]
    y_train, y_test = y[:split_idx], y[split_idx:]
    if len(np.unique(y_train)) < 2:
        raise ValueError("Training target has only one class; adjust return_threshold_pct or increase history period.")

    target_desc = f"Next {horizon_days} trading-session return > {return_threshold_pct:.2f}%"
    models_dir = Path(settings.ML_MODELS_DIR)
    models_dir.mkdir(parents=True, exist_ok=True)
    version = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

    trained_records: List[MLModelRecord] = []
    best_record: Optional[MLModelRecord] = None
    best_f1 = -1.0

    for algo in algos:
        if algo == "xgboost" and not HAS_XGBOOST:
            continue
        pipe = _make_pipeline(algo)

        # Walk-forward validation (TimeSeriesSplit) on training slice
        n_splits = min(4, max(2, len(X_train) // 120))
        tscv = TimeSeriesSplit(n_splits=n_splits)
        wf_folds: List[Dict[str, Any]] = []
        for fold_idx, (tr_i, va_i) in enumerate(tscv.split(X_train)):
            if len(np.unique(y_train[tr_i])) < 2:
                continue
            fold_pipe = _make_pipeline(algo)
            fold_pipe.fit(X_train.iloc[tr_i], y_train[tr_i])
            preds = fold_pipe.predict(X_train.iloc[va_i])
            m = _metrics_dict(y_train[va_i], preds)
            wf_folds.append({"fold": fold_idx + 1, "samples": int(len(va_i)), **m})

        # Fit full training set & evaluate on chronological hold-out test set
        pipe.fit(X_train, y_train)
        y_pred = pipe.predict(X_test)
        test_metrics = _metrics_dict(y_test, y_pred)
        cm = confusion_matrix(y_test, y_pred, labels=[0, 1]).tolist()
        importances = _extract_feature_importances(pipe, FEATURE_COLUMNS)

        model_name = algo.replace("_", " ").title()
        artifact_path = str(models_dir / f"{algo}_{version}.joblib")
        joblib.dump(
            {
                "pipeline": pipe,
                "feature_columns": FEATURE_COLUMNS,
                "target_definition": target_desc,
                "horizon_days": horizon_days,
                "return_threshold_pct": return_threshold_pct,
                "algorithm": algo,
                "version": version,
            },
            artifact_path,
        )

        avg_wf_f1 = (
            round(float(np.mean([f["f1_score"] for f in wf_folds])), 4) if wf_folds else test_metrics["f1_score"]
        )
        avg_wf_acc = (
            round(float(np.mean([f["accuracy"] for f in wf_folds])), 4) if wf_folds else test_metrics["accuracy"]
        )

        rec = MLModelRecord(
            model_name=model_name,
            algorithm=algo,
            version=version,
            target_definition=target_desc,
            horizon_days=horizon_days,
            return_threshold_pct=return_threshold_pct,
            feature_columns=FEATURE_COLUMNS,
            metrics_json=test_metrics,
            walk_forward_json={"folds": wf_folds, "avg_accuracy": avg_wf_acc, "avg_f1_score": avg_wf_f1},
            confusion_matrix_json=cm,
            feature_importances_json=importances,
            artifact_path=artifact_path,
            training_symbols=sorted(list(dataset["symbol"].unique())),
            training_samples=int(len(X_train)),
            test_samples=int(len(X_test)),
            is_active=False,
        )
        db.add(rec)
        db.flush()
        trained_records.append(rec)

        if test_metrics["f1_score"] >= best_f1:
            best_f1 = test_metrics["f1_score"]
            best_record = rec

    if best_record is not None:
        db.query(MLModelRecord).update({MLModelRecord.is_active: False})
        best_record.is_active = True

    db.commit()
    for r in trained_records:
        db.refresh(r)

    return {
        "target_definition": target_desc,
        "dataset_rows": int(len(dataset)),
        "train_rows": int(len(X_train)),
        "test_rows": int(len(X_test)),
        "positive_rate_pct": round(float(y.mean() * 100.0), 2),
        "models": [serialize_ml_model(r) for r in trained_records],
        "disclaimer": (
            "Classification accuracy and F1-score measure historical directional fit only and do NOT "
            "prove profitability. ML outputs serve solely as supporting evidence in the decision-support engine."
        ),
    }


def serialize_ml_model(rec: MLModelRecord) -> Dict[str, Any]:
    return {
        "id": rec.id,
        "model_name": rec.model_name,
        "algorithm": rec.algorithm,
        "version": rec.version,
        "target_definition": rec.target_definition,
        "horizon_days": rec.horizon_days,
        "return_threshold_pct": rec.return_threshold_pct,
        "feature_columns": rec.feature_columns,
        "metrics": rec.metrics_json,
        "walk_forward": rec.walk_forward_json,
        "confusion_matrix": rec.confusion_matrix_json,
        "feature_importances": rec.feature_importances_json,
        "training_symbols": rec.training_symbols,
        "training_samples": rec.training_samples,
        "test_samples": rec.test_samples,
        "is_active": rec.is_active,
        "trained_at": rec.trained_at.isoformat() if rec.trained_at else None,
    }


def get_active_model(db: Session, model_id: Optional[int] = None) -> Optional[MLModelRecord]:
    if model_id is not None:
        return db.query(MLModelRecord).filter(MLModelRecord.id == model_id).first()
    active = db.query(MLModelRecord).filter(MLModelRecord.is_active.is_(True)).order_by(MLModelRecord.trained_at.desc()).first()
    if active:
        return active
    return db.query(MLModelRecord).order_by(MLModelRecord.trained_at.desc()).first()


def predict_stock(
    db: Session,
    symbol: str,
    model_id: Optional[int] = None,
    feature_override: Optional[Dict[str, Optional[float]]] = None,
    persist: bool = True,
) -> Optional[Dict[str, Any]]:
    model_rec = get_active_model(db, model_id=model_id)
    if not model_rec or not Path(model_rec.artifact_path).exists():
        return None

    stock = get_or_create_stock(db, symbol)
    bundle = joblib.load(model_rec.artifact_path)
    pipe: Pipeline = bundle["pipeline"]
    cols: List[str] = bundle["feature_columns"]

    if feature_override is not None:
        feat_map = feature_override
    else:
        df = get_history_dataframe(db, stock)
        if df.empty or len(df) < 30:
            sync_stock_history(db, stock.symbol, period="2y")
            df = get_history_dataframe(db, stock)
        if df.empty or len(df) < 30:
            return None
        ind = compute_indicators_df(df)
        last = ind.iloc[-1]
        feat_map = {k: (float(last[k]) if (k in ind.columns and pd.notna(last[k])) else None) for k in cols}
        fund = get_latest_fundamental(db, stock)
        if fund:
            if fund.pe_ratio is not None:
                feat_map["pe_ratio"] = float(fund.pe_ratio)
            if fund.roe is not None:
                feat_map["roe"] = float(fund.roe)

    row_vals = {c: (np.nan if feat_map.get(c) is None else float(feat_map[c])) for c in cols}
    X_row = pd.DataFrame([row_vals], columns=cols).replace([np.inf, -np.inf], np.nan)

    probs = pipe.predict_proba(X_row)[0]
    classes = list(pipe.classes_)
    p_up = float(probs[classes.index(1)]) if 1 in classes else 0.0
    p_down = float(probs[classes.index(0)]) if 0 in classes else (1.0 - p_up)

    if p_up >= 0.58:
        signal_label = "Positive"
        pred_class = 1
    elif p_up <= 0.42:
        signal_label = "Negative"
        pred_class = 0
    else:
        signal_label = "Neutral"
        pred_class = 1 if p_up >= 0.5 else 0

    confidence = round(max(p_up, p_down) * 100.0, 2)
    interpretation = (
        f"The {model_rec.model_name} estimates a {p_up * 100:.1f}% probability that {stock.symbol} "
        f"satisfies '{model_rec.target_definition}'. Classification: {signal_label} "
        f"(confidence {confidence:.1f}%). Treat as supporting evidence only, not a price guarantee."
    )

    pred_rec = None
    if persist:
        pred_rec = MLPrediction(
            stock_id=stock.id,
            model_record_id=model_rec.id,
            symbol=stock.symbol,
            model_name=model_rec.model_name,
            predicted_class=pred_class,
            signal_label=signal_label,
            probability_up=round(p_up, 4),
            probability_down=round(p_down, 4),
            confidence=confidence,
            target_definition=model_rec.target_definition,
            features_snapshot={k: (None if pd.isna(v) else round(float(v), 4)) for k, v in row_vals.items()},
            interpretation=interpretation,
        )
        db.add(pred_rec)
        db.commit()
        db.refresh(pred_rec)

    return {
        "prediction_id": pred_rec.id if pred_rec else None,
        "symbol": stock.symbol,
        "model_id": model_rec.id,
        "model_name": model_rec.model_name,
        "algorithm": model_rec.algorithm,
        "predicted_class": pred_class,
        "signal_label": signal_label,
        "probability_up": round(p_up, 4),
        "probability_down": round(p_down, 4),
        "confidence": confidence,
        "target_definition": model_rec.target_definition,
        "interpretation": interpretation,
        "features_used": {k: (None if pd.isna(v) else round(float(v), 4)) for k, v in row_vals.items()},
        "predicted_at": datetime.now(timezone.utc).isoformat(),
    }
