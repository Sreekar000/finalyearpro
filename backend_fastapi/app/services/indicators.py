from typing import Any, Dict, List, Optional
import math
import numpy as np
import pandas as pd


def _clean(val: Any) -> Optional[float]:
    if val is None:
        return None
    try:
        v = float(val)
        if math.isnan(v) or math.isinf(v):
            return None
        return round(v, 4)
    except (TypeError, ValueError):
        return None


def compute_indicators_df(df: pd.DataFrame) -> pd.DataFrame:
    """
    Compute causal technical indicators strictly using past/current rows (no look-ahead bias).
    Expects columns: ['trade_date', 'open', 'high', 'low', 'close', 'volume'] sorted ascending.
    """
    if df is None or df.empty:
        return pd.DataFrame()

    out = df.copy().sort_values("trade_date").reset_index(drop=True)
    for col in ("open", "high", "low", "close", "volume"):
        if col in out.columns:
            out[col] = pd.to_numeric(out[col], errors="coerce")

    close = out["close"]
    volume = out["volume"] if "volume" in out.columns else pd.Series(np.nan, index=out.index)

    # Returns (percentage)
    out["return_1d"] = close.pct_change(1) * 100.0
    out["return_1w"] = close.pct_change(5) * 100.0
    out["return_1m"] = close.pct_change(21) * 100.0
    out["return_1y"] = close.pct_change(252) * 100.0

    # Moving averages
    out["sma_20"] = close.rolling(20, min_periods=20).mean()
    out["sma_50"] = close.rolling(50, min_periods=50).mean()
    out["sma_200"] = close.rolling(200, min_periods=200).mean()
    out["ema_12"] = close.ewm(span=12, adjust=False, min_periods=12).mean()
    out["ema_20"] = close.ewm(span=20, adjust=False, min_periods=20).mean()
    out["ema_26"] = close.ewm(span=26, adjust=False, min_periods=26).mean()

    # RSI (14) using Wilder smoothing
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)
    avg_gain = gain.ewm(alpha=1.0 / 14.0, min_periods=14, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1.0 / 14.0, min_periods=14, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0.0, np.nan)
    out["rsi_14"] = 100.0 - (100.0 / (1.0 + rs))
    # Handle zero-loss / zero-gain edge cases cleanly
    out.loc[(avg_loss == 0) & (avg_gain > 0), "rsi_14"] = 100.0
    out.loc[(avg_gain == 0) & (avg_loss == 0), "rsi_14"] = 50.0

    # MACD (12, 26, 9)
    out["macd"] = out["ema_12"] - out["ema_26"]
    out["macd_signal"] = out["macd"].ewm(span=9, adjust=False, min_periods=9).mean()
    out["macd_hist"] = out["macd"] - out["macd_signal"]

    # Bollinger Bands (20, 2)
    bb_std = close.rolling(20, min_periods=20).std()
    out["bb_mid"] = out["sma_20"]
    out["bb_upper"] = out["sma_20"] + 2.0 * bb_std
    out["bb_lower"] = out["sma_20"] - 2.0 * bb_std
    band_width = (out["bb_upper"] - out["bb_lower"]).replace(0.0, np.nan)
    out["bb_position"] = (close - out["bb_lower"]) / band_width

    # Volume metrics
    out["volume_sma_20"] = volume.rolling(20, min_periods=10).mean()
    out["volume_change_pct"] = volume.pct_change(1) * 100.0
    out["volume_ratio"] = volume / out["volume_sma_20"].replace(0.0, np.nan)

    # Historical Volatility (20-day annualized %)
    daily_ret = close.pct_change(1)
    out["volatility_20d"] = daily_ret.rolling(20, min_periods=20).std() * np.sqrt(252.0) * 100.0

    # Breakout helper: prior 20-day high/low (shifted by 1 to prevent look-ahead)
    if "high" in out.columns:
        out["prev_20d_high"] = out["high"].shift(1).rolling(20, min_periods=15).max()
        out["prev_50d_high"] = out["high"].shift(1).rolling(50, min_periods=30).max()
    if "low" in out.columns:
        out["prev_20d_low"] = out["low"].shift(1).rolling(20, min_periods=15).min()

    # Relative ratios
    out["price_vs_sma20_pct"] = ((close - out["sma_20"]) / out["sma_20"].replace(0.0, np.nan)) * 100.0
    out["price_vs_sma50_pct"] = ((close - out["sma_50"]) / out["sma_50"].replace(0.0, np.nan)) * 100.0
    out["price_vs_sma200_pct"] = ((close - out["sma_200"]) / out["sma_200"].replace(0.0, np.nan)) * 100.0

    return out


def extract_latest_indicator_snapshot(df: pd.DataFrame) -> Dict[str, Optional[float]]:
    if df is None or df.empty:
        return {}
    ind_df = compute_indicators_df(df)
    if ind_df.empty:
        return {}
    last = ind_df.iloc[-1]
    keys = [
        "close", "open", "high", "low", "volume",
        "return_1d", "return_1w", "return_1m", "return_1y",
        "rsi_14", "macd", "macd_signal", "macd_hist",
        "sma_20", "sma_50", "sma_200", "ema_20",
        "bb_upper", "bb_lower", "bb_mid", "bb_position",
        "volatility_20d", "volume_change_pct", "volume_ratio",
        "prev_20d_high", "prev_20d_low", "prev_50d_high",
        "price_vs_sma20_pct", "price_vs_sma50_pct", "price_vs_sma200_pct",
    ]
    return {k: _clean(last.get(k)) for k in keys if k in ind_df.columns}


INDICATOR_CATALOG: List[Dict[str, str]] = [
    {"key": "current_price", "label": "Stock Price (₹)", "category": "Market", "unit": "₹"},
    {"key": "volume", "label": "Volume", "category": "Market", "unit": "shares"},
    {"key": "market_cap", "label": "Market Capitalization (₹)", "category": "Fundamental", "unit": "₹"},
    {"key": "pe_ratio", "label": "P/E Ratio", "category": "Fundamental", "unit": "x"},
    {"key": "forward_pe", "label": "Forward P/E", "category": "Fundamental", "unit": "x"},
    {"key": "pb_ratio", "label": "P/B Ratio", "category": "Fundamental", "unit": "x"},
    {"key": "roe", "label": "ROE (%)", "category": "Fundamental", "unit": "%"},
    {"key": "roi", "label": "ROI / ROA (%)", "category": "Fundamental", "unit": "%"},
    {"key": "eps", "label": "EPS (₹)", "category": "Fundamental", "unit": "₹"},
    {"key": "dividend_yield", "label": "Dividend Yield (%)", "category": "Fundamental", "unit": "%"},
    {"key": "debt_to_equity", "label": "Debt to Equity", "category": "Fundamental", "unit": "x"},
    {"key": "revenue_growth", "label": "Revenue Growth (%)", "category": "Fundamental", "unit": "%"},
    {"key": "earnings_growth", "label": "Earnings Growth (%)", "category": "Fundamental", "unit": "%"},
    {"key": "profit_margin", "label": "Profit Margin (%)", "category": "Fundamental", "unit": "%"},
    {"key": "return_1d", "label": "Daily Return (%)", "category": "Returns", "unit": "%"},
    {"key": "return_1w", "label": "Weekly Return (%)", "category": "Returns", "unit": "%"},
    {"key": "return_1m", "label": "Monthly Return (%)", "category": "Returns", "unit": "%"},
    {"key": "return_1y", "label": "Yearly Return (%)", "category": "Returns", "unit": "%"},
    {"key": "rsi_14", "label": "RSI (14)", "category": "Technical", "unit": ""},
    {"key": "macd", "label": "MACD", "category": "Technical", "unit": ""},
    {"key": "macd_signal", "label": "MACD Signal", "category": "Technical", "unit": ""},
    {"key": "sma_20", "label": "SMA 20", "category": "Technical", "unit": "₹"},
    {"key": "sma_50", "label": "SMA 50", "category": "Technical", "unit": "₹"},
    {"key": "sma_200", "label": "SMA 200", "category": "Technical", "unit": "₹"},
    {"key": "ema_20", "label": "EMA 20", "category": "Technical", "unit": "₹"},
    {"key": "bb_upper", "label": "Bollinger Upper", "category": "Technical", "unit": "₹"},
    {"key": "bb_lower", "label": "Bollinger Lower", "category": "Technical", "unit": "₹"},
    {"key": "volatility_20d", "label": "20D Volatility (%)", "category": "Technical", "unit": "%"},
    {"key": "volume_ratio", "label": "Volume / 20D Avg Ratio", "category": "Technical", "unit": "x"},
    {"key": "prev_20d_high", "label": "Previous 20D High", "category": "Technical", "unit": "₹"},
    {"key": "price_vs_sma50_pct", "label": "Price vs SMA50 (%)", "category": "Technical", "unit": "%"},
    {"key": "price_vs_sma200_pct", "label": "Price vs SMA200 (%)", "category": "Technical", "unit": "%"},
]
