from typing import Dict, List
from sqlalchemy.orm import Session
from app.models import PredefinedStrategy


PREDEFINED_STRATEGY_DEFINITIONS: List[Dict] = [
    {
        "code": "value_investing",
        "name": "Value Investing Strategy",
        "category": "Fundamental",
        "description": "Targets fundamentally undervalued companies trading at conservative valuation multiples with solid profitability.",
        "purpose": "Identify quality equities priced below intrinsic value proxies (low P/E, moderate P/B, positive earnings, reasonable ROE).",
        "default_signal": "BUY",
        "logical_operator": "AND",
        "conditions_json": [
            {"indicator": "pe_ratio", "operator": "<", "value": 20, "connector": "AND", "label": "P/E Ratio < 20"},
            {"indicator": "pb_ratio", "operator": "<", "value": 3.5, "connector": "AND", "label": "P/B Ratio < 3.5"},
            {"indicator": "roe", "operator": ">=", "value": 12, "connector": "AND", "label": "ROE >= 12%"},
            {"indicator": "eps", "operator": ">", "value": 0, "connector": "AND", "label": "Positive EPS"},
        ],
        "sell_conditions_json": [
            {"indicator": "pe_ratio", "operator": ">", "value": 45, "connector": "OR", "label": "Expensive P/E > 45"},
            {"indicator": "pb_ratio", "operator": ">", "value": 10, "connector": "OR", "label": "Extended P/B > 10"},
        ],
    },
    {
        "code": "growth_investing",
        "name": "Growth Investing Strategy",
        "category": "Fundamental",
        "description": "Focuses on companies demonstrating strong revenue expansion, earnings momentum, and healthy capital returns.",
        "purpose": "Discover expanding businesses capable of compounding earnings faster than the broader NSE market.",
        "default_signal": "BUY",
        "logical_operator": "AND",
        "conditions_json": [
            {"indicator": "revenue_growth", "operator": ">=", "value": 10, "connector": "AND", "label": "Revenue Growth >= 10%"},
            {"indicator": "roe", "operator": ">=", "value": 15, "connector": "AND", "label": "ROE >= 15%"},
            {"indicator": "profit_margin", "operator": ">=", "value": 8, "connector": "AND", "label": "Profit Margin >= 8%"},
        ],
        "sell_conditions_json": [
            {"indicator": "revenue_growth", "operator": "<", "value": -5, "connector": "AND", "label": "Revenue Contracting < -5%"},
        ],
    },
    {
        "code": "dividend_investing",
        "name": "Dividend Investing Strategy",
        "category": "Income",
        "description": "Screens profitable equities offering attractive, sustainable dividend yields with positive earnings coverage.",
        "purpose": "Highlight income-generating NSE stocks suitable for steady cash yield alongside equity stability.",
        "default_signal": "BUY",
        "logical_operator": "AND",
        "conditions_json": [
            {"indicator": "dividend_yield", "operator": ">=", "value": 2.0, "connector": "AND", "label": "Dividend Yield >= 2%"},
            {"indicator": "eps", "operator": ">", "value": 0, "connector": "AND", "label": "Positive EPS"},
            {"indicator": "pe_ratio", "operator": "<=", "value": 30, "connector": "AND", "label": "P/E <= 30"},
        ],
        "sell_conditions_json": [
            {"indicator": "dividend_yield", "operator": "<", "value": 0.5, "connector": "AND", "label": "Low Dividend Yield < 0.5%"},
        ],
    },
    {
        "code": "momentum",
        "name": "Momentum Strategy",
        "category": "Technical",
        "description": "Captures stocks showing sustained upward price momentum without extreme overbought exhaustion.",
        "purpose": "Ride established positive price trends supported by moving average alignment and healthy RSI.",
        "default_signal": "BUY",
        "logical_operator": "AND",
        "conditions_json": [
            {"indicator": "return_1m", "operator": ">", "value": 2.0, "connector": "AND", "label": "1M Return > 2%"},
            {"indicator": "current_price", "operator": ">", "value": 0, "compare_to_indicator": "sma_50", "connector": "AND", "label": "Price > SMA 50"},
            {"indicator": "rsi_14", "operator": ">=", "value": 45, "connector": "AND", "label": "RSI >= 45"},
            {"indicator": "rsi_14", "operator": "<=", "value": 72, "connector": "AND", "label": "RSI <= 72"},
        ],
        "sell_conditions_json": [
            {"indicator": "return_1m", "operator": "<", "value": -5.0, "connector": "AND", "label": "1M Return < -5%"},
            {"indicator": "current_price", "operator": "<", "value": 0, "compare_to_indicator": "sma_50", "connector": "AND", "label": "Price < SMA 50"},
        ],
    },
    {
        "code": "ma_crossover",
        "name": "Moving Average Crossover Strategy",
        "category": "Technical",
        "description": "Classic trend-following golden cross / death cross strategy comparing SMA 50 against SMA 200.",
        "purpose": "Detect medium-to-long-term bullish regime shifts when shorter moving averages exceed longer baselines.",
        "default_signal": "BUY",
        "logical_operator": "AND",
        "conditions_json": [
            {"indicator": "sma_50", "operator": ">", "value": 0, "compare_to_indicator": "sma_200", "connector": "AND", "label": "SMA 50 > SMA 200 (Golden Cross)"},
            {"indicator": "current_price", "operator": ">", "value": 0, "compare_to_indicator": "sma_20", "connector": "AND", "label": "Price > SMA 20"},
        ],
        "sell_conditions_json": [
            {"indicator": "sma_50", "operator": "<", "value": 0, "compare_to_indicator": "sma_200", "connector": "AND", "label": "SMA 50 < SMA 200 (Death Cross)"},
        ],
    },
    {
        "code": "rsi_based",
        "name": "RSI-Based Strategy",
        "category": "Technical",
        "description": "Mean-reversion oscillator strategy identifying oversold bounce candidates and overbought caution zones.",
        "purpose": "Flag stocks where RSI(14) signals oversold reversal potential (< 35) or overbought exhaustion (> 70).",
        "default_signal": "BUY",
        "logical_operator": "AND",
        "conditions_json": [
            {"indicator": "rsi_14", "operator": "<", "value": 38, "connector": "AND", "label": "RSI(14) < 38 (Oversold Zone)"},
        ],
        "sell_conditions_json": [
            {"indicator": "rsi_14", "operator": ">", "value": 72, "connector": "AND", "label": "RSI(14) > 72 (Overbought Zone)"},
        ],
    },
    {
        "code": "low_pe",
        "name": "Low P/E Strategy",
        "category": "Valuation",
        "description": "Targets stocks trading at low trailing P/E multiples while maintaining positive profitability.",
        "purpose": "Surface potentially discounted earnings streams across the NSE equity universe.",
        "default_signal": "BUY",
        "logical_operator": "AND",
        "conditions_json": [
            {"indicator": "pe_ratio", "operator": ">", "value": 0, "connector": "AND", "label": "Positive P/E > 0"},
            {"indicator": "pe_ratio", "operator": "<=", "value": 15, "connector": "AND", "label": "P/E Ratio <= 15"},
            {"indicator": "eps", "operator": ">", "value": 0, "connector": "AND", "label": "EPS > 0"},
        ],
        "sell_conditions_json": [
            {"indicator": "pe_ratio", "operator": ">", "value": 40, "connector": "AND", "label": "P/E Ratio > 40"},
        ],
    },
    {
        "code": "high_roe",
        "name": "High ROE Strategy",
        "category": "Quality",
        "description": "Selects capital-efficient compounders delivering consistently elevated Return on Equity.",
        "purpose": "Isolate high-quality franchises with strong competitive moats and superior equity efficiency.",
        "default_signal": "BUY",
        "logical_operator": "AND",
        "conditions_json": [
            {"indicator": "roe", "operator": ">=", "value": 20, "connector": "AND", "label": "ROE >= 20%"},
            {"indicator": "profit_margin", "operator": ">=", "value": 10, "connector": "AND", "label": "Profit Margin >= 10%"},
        ],
        "sell_conditions_json": [
            {"indicator": "roe", "operator": "<", "value": 5, "connector": "AND", "label": "Weak ROE < 5%"},
        ],
    },
    {
        "code": "breakout",
        "name": "Breakout Strategy",
        "category": "Technical",
        "description": "Detects price breaking near or above its prior 20-day high accompanied by above-average trading volume.",
        "purpose": "Capture early breakout expansions with volume confirmation while avoiding low-liquidity spikes.",
        "default_signal": "BUY",
        "logical_operator": "AND",
        "conditions_json": [
            {"indicator": "current_price", "operator": ">=", "value": 0, "compare_to_indicator": "prev_20d_high", "connector": "AND", "label": "Price >= Prior 20D High"},
            {"indicator": "volume_ratio", "operator": ">=", "value": 1.2, "connector": "AND", "label": "Volume >= 1.2x 20D Avg"},
        ],
        "sell_conditions_json": [
            {"indicator": "current_price", "operator": "<", "value": 0, "compare_to_indicator": "prev_20d_low", "connector": "AND", "label": "Price < Prior 20D Low"},
        ],
    },
]


def seed_predefined_strategies(db: Session) -> int:
    """Idempotently seed predefined strategies in PostgreSQL/SQLite."""
    existing = {s.code: s for s in db.query(PredefinedStrategy).all()}
    created = 0
    for item in PREDEFINED_STRATEGY_DEFINITIONS:
        if item["code"] not in existing:
            db.add(PredefinedStrategy(**item, is_enabled=True, is_system=True))
            created += 1
    if created:
        db.commit()
    return created
