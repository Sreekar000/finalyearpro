"""End-to-end live verification script using real NSE EQUITY_L.csv and Yahoo Finance data."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import Base, SessionLocal, engine
from app.models import FinalSignal, User
from app.security import hash_password
from app.services.ai_explainer import generate_explanation
from app.services.backtester import run_backtest
from app.services.decision_engine import generate_decision
from app.services.market_sync import sync_nse_universe, sync_stock_full
from app.services.ml_service import train_models
from app.services.predefined_strategies import seed_predefined_strategies


def main():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_predefined_strategies(db)

        user = db.query(User).filter(User.email == "smoke@example.com").first()
        if not user:
            user = User(name="Smoke Test", email="smoke@example.com", password_hash=hash_password("Password123!"))
            db.add(user)
            db.commit()
            db.refresh(user)

        print("1) Syncing NSE equity universe dynamically...")
        u = sync_nse_universe(db)
        print("   Universe:", u)

        print("2) Fetching live fundamentals & 2Y OHLCV history...")
        symbols = ["RELIANCE", "TCS", "INFY", "HDFCBANK", "ITC"]
        for s in symbols:
            f = sync_stock_full(db, s, period="2y")
            if f:
                print(
                    f"   {s}: price={f.current_price}, pe={f.pe_ratio}, roe={f.roe}, "
                    f"rsi={f.rsi_14}, 1m={f.return_1m}%, src={f.data_source}"
                )
            else:
                print(f"   {s}: UNAVAILABLE")

        print("3) Running causal backtest on RELIANCE (ma_crossover)...")
        bt = run_backtest(db, "RELIANCE", "predefined", predefined_code="ma_crossover", user_id=user.id)
        print(
            f"   BT return={bt['total_return_pct']}% vs NIFTY={bt['benchmark_return_pct']}%, "
            f"alpha={bt['alpha_pct']}%, sharpe={bt['sharpe_ratio']}, max_dd={bt['max_drawdown_pct']}%, "
            f"win_rate={bt['win_rate_pct']}%, trades={bt['total_trades']}"
        )

        print("4) Training ML models (Logistic Regression, Random Forest, XGBoost)...")
        ml_res = train_models(
            db,
            symbols=symbols,
            period="2y",
            horizon_days=5,
            return_threshold_pct=1.5,
        )
        print(f"   Dataset rows={ml_res['dataset_rows']}, positive_rate={ml_res['positive_rate_pct']}%")
        for m in ml_res["models"]:
            print(
                f"   {m['model_name']}: acc={m['metrics']['accuracy']}, prec={m['metrics']['precision']}, "
                f"rec={m['metrics']['recall']}, f1={m['metrics']['f1_score']}, wf_f1={m['walk_forward']['avg_f1_score']}"
            )

        print("5) Running Decision-Support Engine & AI Explanation for RELIANCE...")
        dec = generate_decision(db, "RELIANCE", user=user, include_ml=True, persist=True)
        sig = db.query(FinalSignal).filter(FinalSignal.id == dec["signal_id"]).first()
        exp = generate_explanation(db, sig, user_id=user.id, use_llm=False)
        print(
            f"   Decision={dec['final_decision']}, Agreement={dec['agreement_level']}, "
            f"ML={dec['ml_signal']}, Confidence={dec['confidence_score']}%"
        )
        print(f"   Explanation: {exp['explanation_text'][:220]}...")
        print("ALL_E2E_OK")
    finally:
        db.close()


if __name__ == "__main__":
    main()
