from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
import math
import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from app.models import BacktestResult, PredefinedStrategy, UserStrategy
from app.services.indicators import compute_indicators_df
from app.services.market_sync import get_latest_fundamental, get_or_create_stock, get_history_dataframe, sync_stock_history
from app.services.rule_engine import evaluate_condition_list


# Mapping row columns to indicator keys used in strategies
def _row_to_data(row: pd.Series, static_fundamentals: Dict[str, Optional[float]]) -> Dict[str, Optional[float]]:
    data: Dict[str, Optional[float]] = {}
    for col in row.index:
        val = row[col]
        if col == "trade_date":
            continue
        try:
            fv = float(val)
            data[col] = None if (math.isnan(fv) or math.isinf(fv)) else fv
        except (TypeError, ValueError):
            continue
    data["current_price"] = data.get("close")
    # Note: Historical point-in-time fundamentals are generally unavailable from free APIs;
    # we annotate this clearly in backtest notes to avoid hiding survivorship/PIT limitations.
    for k, v in static_fundamentals.items():
        if k not in data and v is not None:
            data[k] = v
    return data


def _compute_sharpe(equity_values: List[float], risk_free_annual: float = 0.06) -> Optional[float]:
    if len(equity_values) < 10:
        return None
    s = pd.Series(equity_values, dtype=float)
    rets = s.pct_change().dropna()
    if rets.empty or rets.std() == 0:
        return None
    rf_daily = risk_free_annual / 252.0
    excess = rets - rf_daily
    return round(float((excess.mean() / excess.std()) * np.sqrt(252.0)), 3)


def _compute_max_drawdown(equity_values: List[float]) -> Optional[float]:
    if not equity_values:
        return None
    arr = np.array(equity_values, dtype=float)
    peak = np.maximum.accumulate(arr)
    dd = (arr - peak) / np.where(peak == 0, np.nan, peak) * 100.0
    valid = dd[~np.isnan(dd)]
    return round(float(valid.min()), 2) if valid.size > 0 else None


def run_backtest(
    db: Session,
    symbol: str,
    strategy_type: str,
    strategy_id: Optional[int] = None,
    predefined_code: Optional[str] = "ma_crossover",
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    initial_capital: float = 100000.0,
    brokerage_pct: float = 0.05,
    tax_pct: float = 0.10,
    slippage_pct: float = 0.05,
    benchmark_symbol: str = "^NSEI",
    user_id: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Causal bar-by-bar backtest engine.
    Signals generated at close of day t execute at open (or close if open missing) of day t+1
    to prevent look-ahead bias!
    """
    stock = get_or_create_stock(db, symbol)
    end_dt = end_date or date.today()
    start_dt = start_date or (end_dt - timedelta(days=365 * 2))

    # Pull extra warm-up history (280 calendar days) before start_date for SMA200/indicators
    sync_period = "5y" if (end_dt - start_dt).days > 700 else "2y"
    df_all = get_history_dataframe(db, stock)
    if df_all.empty or df_all["trade_date"].min() > (start_dt - timedelta(days=60)):
        sync_stock_history(db, stock.symbol, period=sync_period)
        df_all = get_history_dataframe(db, stock)

    if df_all.empty or len(df_all) < 30:
        raise ValueError(f"Insufficient historical OHLCV data for {stock.symbol} to run backtest.")

    # Resolve strategy conditions
    strategy_name = ""
    strategy_ref_id = ""
    buy_conditions: List[Dict[str, Any]] = []
    sell_conditions: List[Dict[str, Any]] = []
    logic = "AND"

    if strategy_type == "custom":
        if strategy_id is None:
            raise ValueError("strategy_id is required for custom strategy backtest.")
        strat = db.query(UserStrategy).filter(UserStrategy.id == strategy_id).first()
        if not strat:
            raise ValueError(f"Custom strategy #{strategy_id} not found.")
        strategy_name = strat.name
        strategy_ref_id = str(strat.id)
        logic = strat.logical_operator
        buy_conditions = [
            {
                "indicator": c.indicator,
                "operator": c.operator,
                "value": c.value,
                "compare_to_indicator": c.compare_to_indicator,
                "connector": c.connector or strat.logical_operator,
                "label": c.label,
            }
            for c in sorted(strat.conditions, key=lambda x: x.order_index)
        ]
    else:
        code = predefined_code or "ma_crossover"
        pstrat = db.query(PredefinedStrategy).filter(PredefinedStrategy.code == code).first()
        if not pstrat:
            raise ValueError(f"Predefined strategy '{code}' not found.")
        strategy_name = pstrat.name
        strategy_ref_id = pstrat.code
        logic = pstrat.logical_operator
        buy_conditions = pstrat.conditions_json or []
        sell_conditions = pstrat.sell_conditions_json or []

    # Check if strategy references fundamental fields (flag point-in-time caveat!)
    technical_keys = {
        "close", "open", "high", "low", "volume", "current_price",
        "return_1d", "return_1w", "return_1m", "return_1y",
        "rsi_14", "macd", "macd_signal", "macd_hist",
        "sma_20", "sma_50", "sma_200", "ema_20", "ema_12", "ema_26",
        "bb_upper", "bb_lower", "bb_mid", "bb_position",
        "volatility_20d", "volume_ratio", "volume_change_pct",
        "prev_20d_high", "prev_20d_low", "prev_50d_high",
        "price_vs_sma20_pct", "price_vs_sma50_pct", "price_vs_sma200_pct",
    }
    uses_fundamentals = any(
        c["indicator"] not in technical_keys
        or (c.get("compare_to_indicator") and c["compare_to_indicator"] not in technical_keys)
        for c in (buy_conditions + sell_conditions)
    )
    static_fund: Dict[str, Optional[float]] = {}
    caveat_notes: List[str] = [
        "Execution model: Signal evaluated at close(t), filled at open(t+1) with brokerage, tax, and slippage."
    ]
    if uses_fundamentals:
        fund = get_latest_fundamental(db, stock)
        if fund:
            for col in (
                "pe_ratio", "forward_pe", "pb_ratio", "roe", "roi", "eps",
                "dividend_yield", "debt_to_equity", "revenue_growth",
                "earnings_growth", "profit_margin", "market_cap",
            ):
                static_fund[col] = getattr(fund, col, None)
        caveat_notes.append(
            "Warning: Free data sources do not provide historical point-in-time fundamentals; "
            "latest fundamental values are held constant when evaluating fundamental rules."
        )

    # Compute indicators strictly causally across full history, then slice to [start_dt, end_dt]
    ind_df = compute_indicators_df(df_all)
    ind_df = ind_df[(ind_df["trade_date"] >= start_dt) & (ind_df["trade_date"] <= end_dt)].reset_index(drop=True)
    if len(ind_df) < 5:
        raise ValueError("Selected date range has fewer than 5 trading sessions.")

    # Benchmark series (NIFTY 50)
    bench_df = pd.DataFrame()
    try:
        bench_stock, _, _ = sync_stock_history(db, benchmark_symbol, period=sync_period)
        bench_df = get_history_dataframe(db, bench_stock, start_date=start_dt, end_date=end_dt)
    except Exception:
        bench_df = pd.DataFrame()
    bench_map: Dict[str, float] = {}
    bench_start_price: Optional[float] = None
    if not bench_df.empty:
        bench_df = bench_df.dropna(subset=["close"]).sort_values("trade_date")
        if not bench_df.empty:
            bench_start_price = float(bench_df.iloc[0]["close"])
            for _, br in bench_df.iterrows():
                bench_map[str(br["trade_date"])] = float(br["close"])

    # Simulation state
    cash = float(initial_capital)
    shares = 0.0
    entry_price = 0.0
    entry_date = None
    entry_cost_paid = 0.0
    pending_action: Optional[str] = None  # "BUY" | "SELL"

    buy_cost_rate = (brokerage_pct + slippage_pct) / 100.0
    sell_cost_rate = (brokerage_pct + tax_pct + slippage_pct) / 100.0

    trades: List[Dict[str, Any]] = []
    equity_curve: List[Dict[str, Any]] = []
    equity_values: List[float] = []

    for i in range(len(ind_df)):
        row = ind_df.iloc[i]
        td_str = str(row["trade_date"])
        close_px = float(row["close"]) if pd.notna(row["close"]) else None
        open_px = float(row["open"]) if pd.notna(row["open"]) and float(row["open"]) > 0 else close_px
        if close_px is None or open_px is None:
            continue

        # 1) Execute pending signal from day t-1 at today's open (no look-ahead bias!)
        if pending_action == "BUY" and shares == 0.0 and cash > 0:
            exec_px = open_px * (1.0 + slippage_pct / 100.0)
            fee = cash * (brokerage_pct / 100.0)
            investable = max(cash - fee, 0.0)
            shares = investable / exec_px
            entry_price = exec_px
            entry_date = td_str
            entry_cost_paid = fee
            cash = 0.0
        elif pending_action == "SELL" and shares > 0.0:
            exec_px = open_px * (1.0 - slippage_pct / 100.0)
            gross = shares * exec_px
            fee = gross * ((brokerage_pct + tax_pct) / 100.0)
            net = max(gross - fee, 0.0)
            pnl = net - (shares * entry_price + entry_cost_paid)
            pnl_pct = (pnl / (shares * entry_price + entry_cost_paid)) * 100.0 if (shares * entry_price) > 0 else 0.0
            trades.append(
                {
                    "entry_date": entry_date,
                    "exit_date": td_str,
                    "entry_price": round(entry_price, 2),
                    "exit_price": round(exec_px, 2),
                    "quantity": round(shares, 4),
                    "pnl": round(pnl, 2),
                    "pnl_pct": round(pnl_pct, 2),
                    "fees": round(entry_cost_paid + fee, 2),
                }
            )
            cash = net
            shares = 0.0
            entry_price = 0.0
            entry_date = None
            entry_cost_paid = 0.0
        pending_action = None

        # 2) Mark-to-market equity at close(t)
        equity = cash + shares * close_px
        equity_values.append(equity)

        bench_equity = None
        if bench_start_price and td_str in bench_map:
            bench_equity = round(initial_capital * (bench_map[td_str] / bench_start_price), 2)

        equity_curve.append(
            {
                "date": td_str,
                "equity": round(equity, 2),
                "benchmark": bench_equity,
                "price": round(close_px, 2),
                "in_position": shares > 0,
            }
        )

        # 3) Evaluate signal at close(t) to queue for t+1 open
        if i < len(ind_df) - 1:
            row_data = _row_to_data(row, static_fund)
            buy_passed, _, _ = evaluate_condition_list(buy_conditions, row_data, logic)
            if shares == 0.0 and buy_passed is True:
                pending_action = "BUY"
            elif shares > 0.0:
                if sell_conditions:
                    sell_passed, _, _ = evaluate_condition_list(sell_conditions, row_data, "AND")
                    if sell_passed is True:
                        pending_action = "SELL"
                elif buy_passed is False:
                    pending_action = "SELL"

    # Close open position at final close for reporting
    final_capital = equity_values[-1] if equity_values else initial_capital
    if shares > 0 and len(ind_df) > 0:
        last_close = float(ind_df.iloc[-1]["close"])
        gross = shares * last_close
        fee = gross * sell_cost_rate
        net = max(gross - fee, 0.0)
        pnl = net - (shares * entry_price + entry_cost_paid)
        pnl_pct = (pnl / (shares * entry_price + entry_cost_paid)) * 100.0 if (shares * entry_price) > 0 else 0.0
        trades.append(
            {
                "entry_date": entry_date,
                "exit_date": str(ind_df.iloc[-1]["trade_date"]) + " (MTM)",
                "entry_price": round(entry_price, 2),
                "exit_price": round(last_close, 2),
                "quantity": round(shares, 4),
                "pnl": round(pnl, 2),
                "pnl_pct": round(pnl_pct, 2),
                "fees": round(entry_cost_paid + fee, 2),
            }
        )
        final_capital = cash + net

    total_return_pct = ((final_capital - initial_capital) / initial_capital) * 100.0
    n_days = max((ind_df.iloc[-1]["trade_date"] - ind_df.iloc[0]["trade_date"]).days, 1)
    years = n_days / 365.25
    cagr_pct = ((final_capital / initial_capital) ** (1.0 / years) - 1.0) * 100.0 if (final_capital > 0 and years > 0.05) else total_return_pct

    # Benchmark return
    bench_return_pct = None
    alpha_pct = None
    if bench_start_price and bench_map:
        last_b = list(bench_map.values())[-1]
        bench_return_pct = round(((last_b - bench_start_price) / bench_start_price) * 100.0, 2)
        alpha_pct = round(total_return_pct - bench_return_pct, 2)

    winning = [t for t in trades if t["pnl"] > 0]
    losing = [t for t in trades if t["pnl"] <= 0]
    win_rate = round((len(winning) / len(trades)) * 100.0, 2) if trades else 0.0
    gross_profit = sum(t["pnl"] for t in winning)
    gross_loss = abs(sum(t["pnl"] for t in losing))
    profit_factor = round(gross_profit / gross_loss, 2) if gross_loss > 0 else (99.99 if gross_profit > 0 else 0.0)
    max_dd = _compute_max_drawdown(equity_values)
    sharpe = _compute_sharpe(equity_values)

    rec = BacktestResult(
        user_id=user_id,
        stock_id=stock.id,
        symbol=stock.symbol,
        strategy_type=strategy_type,
        strategy_ref_id=strategy_ref_id,
        strategy_name=strategy_name,
        start_date=ind_df.iloc[0]["trade_date"],
        end_date=ind_df.iloc[-1]["trade_date"],
        initial_capital=round(initial_capital, 2),
        final_capital=round(final_capital, 2),
        brokerage_pct=brokerage_pct,
        tax_pct=tax_pct,
        slippage_pct=slippage_pct,
        benchmark_symbol=benchmark_symbol,
        total_return_pct=round(total_return_pct, 2),
        benchmark_return_pct=bench_return_pct,
        alpha_pct=alpha_pct,
        cagr_pct=round(cagr_pct, 2),
        max_drawdown_pct=max_dd,
        win_rate_pct=win_rate,
        profit_factor=profit_factor,
        sharpe_ratio=sharpe,
        total_trades=len(trades),
        winning_trades=len(winning),
        losing_trades=len(losing),
        equity_curve_json=equity_curve,
        trades_json=trades,
        parameters_json={
            "buy_conditions": buy_conditions,
            "sell_conditions": sell_conditions,
            "logical_operator": logic,
        },
        notes=" ".join(caveat_notes),
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)

    return serialize_backtest(rec)


def serialize_backtest(rec: BacktestResult) -> Dict[str, Any]:
    return {
        "id": rec.id,
        "symbol": rec.symbol,
        "strategy_type": rec.strategy_type,
        "strategy_ref_id": rec.strategy_ref_id,
        "strategy_name": rec.strategy_name,
        "start_date": rec.start_date.isoformat() if rec.start_date else None,
        "end_date": rec.end_date.isoformat() if rec.end_date else None,
        "initial_capital": rec.initial_capital,
        "final_capital": rec.final_capital,
        "brokerage_pct": rec.brokerage_pct,
        "tax_pct": rec.tax_pct,
        "slippage_pct": rec.slippage_pct,
        "benchmark_symbol": rec.benchmark_symbol,
        "total_return_pct": rec.total_return_pct,
        "benchmark_return_pct": rec.benchmark_return_pct,
        "alpha_pct": rec.alpha_pct,
        "cagr_pct": rec.cagr_pct,
        "max_drawdown_pct": rec.max_drawdown_pct,
        "win_rate_pct": rec.win_rate_pct,
        "profit_factor": rec.profit_factor,
        "sharpe_ratio": rec.sharpe_ratio,
        "total_trades": rec.total_trades,
        "winning_trades": rec.winning_trades,
        "losing_trades": rec.losing_trades,
        "equity_curve": rec.equity_curve_json or [],
        "trades": rec.trades_json or [],
        "notes": rec.notes,
        "created_at": rec.created_at.isoformat() if rec.created_at else None,
    }
