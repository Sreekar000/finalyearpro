from datetime import datetime, date, timezone
from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(32), default="user", nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    balance = Column(Float, default=1000000.0, nullable=False)
    risk_profile = Column(String(32), default="moderate", nullable=False)
    # Conflict resolution config for Decision-Support Engine
    conflict_resolution_mode = Column(String(48), default="conservative", nullable=False)
    ml_weight = Column(Float, default=0.25, nullable=False)
    user_rule_weight = Column(Float, default=0.45, nullable=False)
    predefined_strategy_weight = Column(Float, default=0.30, nullable=False)
    email_notifications = Column(Boolean, default=False, nullable=False)
    scan_enabled = Column(Boolean, default=True, nullable=False)
    settings_json = Column(JSON, default=dict, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    strategies = relationship("UserStrategy", back_populates="user", cascade="all, delete-orphan")
    watchlists = relationship("Watchlist", back_populates="user", cascade="all, delete-orphan")
    alerts = relationship("AlertRule", back_populates="user", cascade="all, delete-orphan")
    notifications = relationship("Notification", back_populates="user", cascade="all, delete-orphan")
    backtests = relationship("BacktestResult", back_populates="user", cascade="all, delete-orphan")
    strategy_prefs = relationship("UserPredefinedStrategyPref", back_populates="user", cascade="all, delete-orphan")


class Stock(Base):
    __tablename__ = "stocks"

    id = Column(Integer, primary_key=True, index=True)
    symbol = Column(String(32), unique=True, nullable=False, index=True)  # e.g. RELIANCE
    yahoo_symbol = Column(String(40), unique=True, nullable=False, index=True)  # e.g. RELIANCE.NS
    company_name = Column(String(255), nullable=False, index=True)
    isin = Column(String(32), nullable=True, index=True)
    exchange = Column(String(16), default="NSE", nullable=False)
    series = Column(String(16), default="EQ", nullable=False)
    sector = Column(String(120), nullable=True, index=True)
    industry = Column(String(160), nullable=True)
    listing_date = Column(Date, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    data_source = Column(String(64), default="NSE_CSV", nullable=False)
    last_updated = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    market_data = relationship("MarketData", back_populates="stock", cascade="all, delete-orphan")
    fundamentals = relationship("FundamentalData", back_populates="stock", cascade="all, delete-orphan")


class MarketData(Base):
    __tablename__ = "market_data"
    __table_args__ = (
        UniqueConstraint("stock_id", "trade_date", name="uq_market_data_stock_date"),
        Index("ix_market_data_symbol_date", "stock_id", "trade_date"),
    )

    id = Column(Integer, primary_key=True, index=True)
    stock_id = Column(Integer, ForeignKey("stocks.id", ondelete="CASCADE"), nullable=False, index=True)
    trade_date = Column(Date, nullable=False, index=True)
    open = Column(Float, nullable=True)
    high = Column(Float, nullable=True)
    low = Column(Float, nullable=True)
    close = Column(Float, nullable=True)
    adj_close = Column(Float, nullable=True)
    volume = Column(Float, nullable=True)
    data_source = Column(String(64), default="yfinance", nullable=False)
    fetched_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    stock = relationship("Stock", back_populates="market_data")


class FundamentalData(Base):
    __tablename__ = "fundamental_data"
    __table_args__ = (
        UniqueConstraint("stock_id", "as_of_date", name="uq_fundamental_stock_date"),
        Index("ix_fundamental_stock_asof", "stock_id", "as_of_date"),
    )

    id = Column(Integer, primary_key=True, index=True)
    stock_id = Column(Integer, ForeignKey("stocks.id", ondelete="CASCADE"), nullable=False, index=True)
    as_of_date = Column(Date, default=date.today, nullable=False)
    current_price = Column(Float, nullable=True)
    previous_close = Column(Float, nullable=True)
    day_open = Column(Float, nullable=True)
    day_high = Column(Float, nullable=True)
    day_low = Column(Float, nullable=True)
    volume = Column(Float, nullable=True)
    avg_volume = Column(Float, nullable=True)
    market_cap = Column(Float, nullable=True)
    pe_ratio = Column(Float, nullable=True)
    forward_pe = Column(Float, nullable=True)
    pb_ratio = Column(Float, nullable=True)
    roe = Column(Float, nullable=True)  # percentage e.g. 18.5
    roi = Column(Float, nullable=True)  # percentage e.g. 15.2 (Return on Assets/Investment/ROCE proxy)
    eps = Column(Float, nullable=True)
    dividend_yield = Column(Float, nullable=True)  # percentage e.g. 1.2
    debt_to_equity = Column(Float, nullable=True)
    revenue_growth = Column(Float, nullable=True)  # percentage
    earnings_growth = Column(Float, nullable=True)  # percentage
    profit_margin = Column(Float, nullable=True)  # percentage
    beta = Column(Float, nullable=True)
    week_52_high = Column(Float, nullable=True)
    week_52_low = Column(Float, nullable=True)
    # Calculated returns (percentage)
    return_1d = Column(Float, nullable=True)
    return_1w = Column(Float, nullable=True)
    return_1m = Column(Float, nullable=True)
    return_1y = Column(Float, nullable=True)
    # Latest cached technical snapshot
    rsi_14 = Column(Float, nullable=True)
    macd = Column(Float, nullable=True)
    macd_signal = Column(Float, nullable=True)
    sma_20 = Column(Float, nullable=True)
    sma_50 = Column(Float, nullable=True)
    sma_200 = Column(Float, nullable=True)
    ema_20 = Column(Float, nullable=True)
    bb_upper = Column(Float, nullable=True)
    bb_lower = Column(Float, nullable=True)
    volatility_20d = Column(Float, nullable=True)
    data_source = Column(String(64), default="yfinance", nullable=False)
    fetched_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    stock = relationship("Stock", back_populates="fundamentals")


class UserStrategy(Base):
    __tablename__ = "user_strategies"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(160), nullable=False)
    description = Column(Text, nullable=True)
    signal_type = Column(String(16), default="BUY", nullable=False)  # BUY | SELL | HOLD
    logical_operator = Column(String(8), default="AND", nullable=False)  # AND | OR
    is_active = Column(Boolean, default=True, nullable=False)
    apply_to_all = Column(Boolean, default=True, nullable=False)
    target_symbols = Column(JSON, default=list, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user = relationship("User", back_populates="strategies")
    conditions = relationship(
        "StrategyCondition",
        back_populates="strategy",
        cascade="all, delete-orphan",
        order_by="StrategyCondition.order_index",
    )


class StrategyCondition(Base):
    __tablename__ = "strategy_conditions"

    id = Column(Integer, primary_key=True, index=True)
    strategy_id = Column(Integer, ForeignKey("user_strategies.id", ondelete="CASCADE"), nullable=False, index=True)
    indicator = Column(String(64), nullable=False)  # pe_ratio, roe, roi, rsi_14, etc.
    operator = Column(String(8), nullable=False)  # >, <, ==, >=, <=
    value = Column(Float, nullable=False)
    compare_to_indicator = Column(String(64), nullable=True)  # Optional indicator-vs-indicator (e.g. sma_50 > sma_200)
    connector = Column(String(8), default="AND", nullable=False)  # AND | OR (with previous condition)
    order_index = Column(Integer, default=0, nullable=False)
    label = Column(String(120), nullable=True)

    strategy = relationship("UserStrategy", back_populates="conditions")


class PredefinedStrategy(Base):
    __tablename__ = "predefined_strategies"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(64), unique=True, nullable=False, index=True)
    name = Column(String(160), nullable=False)
    category = Column(String(64), nullable=False)  # Value, Growth, Momentum, Technical, etc.
    description = Column(Text, nullable=False)
    purpose = Column(Text, nullable=False)
    default_signal = Column(String(16), default="BUY", nullable=False)
    logical_operator = Column(String(8), default="AND", nullable=False)
    conditions_json = Column(JSON, nullable=False)
    sell_conditions_json = Column(JSON, nullable=True)
    is_enabled = Column(Boolean, default=True, nullable=False)
    is_system = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class UserPredefinedStrategyPref(Base):
    __tablename__ = "user_predefined_strategy_prefs"
    __table_args__ = (
        UniqueConstraint("user_id", "strategy_id", name="uq_user_predef_pref"),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    strategy_id = Column(Integer, ForeignKey("predefined_strategies.id", ondelete="CASCADE"), nullable=False, index=True)
    is_enabled = Column(Boolean, default=True, nullable=False)
    custom_conditions_json = Column(JSON, nullable=True)
    custom_logical_operator = Column(String(8), nullable=True)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user = relationship("User", back_populates="strategy_prefs")
    strategy = relationship("PredefinedStrategy")


class StrategyEvaluationHistory(Base):
    __tablename__ = "strategy_evaluation_history"
    __table_args__ = (
        Index("ix_eval_hist_symbol_time", "symbol", "evaluated_at"),
    )

    id = Column(Integer, primary_key=True, index=True)
    stock_id = Column(Integer, ForeignKey("stocks.id", ondelete="SET NULL"), nullable=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    symbol = Column(String(32), nullable=False, index=True)
    strategy_type = Column(String(24), nullable=False)  # custom | predefined | combined
    strategy_ref_id = Column(String(64), nullable=True)
    strategy_name = Column(String(160), nullable=False)
    signal = Column(String(24), nullable=False, index=True)  # BUY | SELL | HOLD | INSUFFICIENT_DATA
    conditions_passed = Column(Integer, default=0, nullable=False)
    conditions_total = Column(Integer, default=0, nullable=False)
    condition_results = Column(JSON, nullable=False, default=list)
    missing_indicators = Column(JSON, nullable=False, default=list)
    data_source = Column(String(64), nullable=True)
    data_timestamp = Column(DateTime(timezone=True), nullable=True)
    evaluated_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class MLModelRecord(Base):
    __tablename__ = "ml_models"

    id = Column(Integer, primary_key=True, index=True)
    model_name = Column(String(120), nullable=False, index=True)
    algorithm = Column(String(64), nullable=False)  # random_forest | xgboost | logistic_regression
    version = Column(String(48), nullable=False)
    target_definition = Column(String(255), nullable=False)
    horizon_days = Column(Integer, default=5, nullable=False)
    return_threshold_pct = Column(Float, default=2.0, nullable=False)
    feature_columns = Column(JSON, nullable=False)
    metrics_json = Column(JSON, nullable=False)
    walk_forward_json = Column(JSON, nullable=True)
    confusion_matrix_json = Column(JSON, nullable=True)
    feature_importances_json = Column(JSON, nullable=True)
    artifact_path = Column(String(512), nullable=False)
    training_symbols = Column(JSON, default=list, nullable=True)
    training_samples = Column(Integer, default=0, nullable=False)
    test_samples = Column(Integer, default=0, nullable=False)
    is_active = Column(Boolean, default=False, nullable=False, index=True)
    trained_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class MLPrediction(Base):
    __tablename__ = "ml_predictions"
    __table_args__ = (
        Index("ix_ml_pred_symbol_time", "symbol", "predicted_at"),
    )

    id = Column(Integer, primary_key=True, index=True)
    stock_id = Column(Integer, ForeignKey("stocks.id", ondelete="SET NULL"), nullable=True, index=True)
    model_record_id = Column(Integer, ForeignKey("ml_models.id", ondelete="SET NULL"), nullable=True, index=True)
    symbol = Column(String(32), nullable=False, index=True)
    model_name = Column(String(120), nullable=False)
    predicted_class = Column(Integer, nullable=False)  # 1 positive, 0 neutral/negative
    signal_label = Column(String(32), nullable=False)  # Positive | Negative | Neutral
    probability_up = Column(Float, nullable=False)
    probability_down = Column(Float, nullable=False)
    confidence = Column(Float, nullable=False)
    target_definition = Column(String(255), nullable=False)
    features_snapshot = Column(JSON, nullable=True)
    interpretation = Column(Text, nullable=True)
    predicted_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class BacktestResult(Base):
    __tablename__ = "backtesting_results"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    stock_id = Column(Integer, ForeignKey("stocks.id", ondelete="SET NULL"), nullable=True, index=True)
    symbol = Column(String(32), nullable=False, index=True)
    strategy_type = Column(String(24), nullable=False)
    strategy_ref_id = Column(String(64), nullable=True)
    strategy_name = Column(String(160), nullable=False)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    initial_capital = Column(Float, default=100000.0, nullable=False)
    final_capital = Column(Float, nullable=False)
    brokerage_pct = Column(Float, default=0.05, nullable=False)
    tax_pct = Column(Float, default=0.10, nullable=False)
    slippage_pct = Column(Float, default=0.05, nullable=False)
    benchmark_symbol = Column(String(32), default="^NSEI", nullable=False)
    total_return_pct = Column(Float, nullable=False)
    benchmark_return_pct = Column(Float, nullable=True)
    alpha_pct = Column(Float, nullable=True)
    cagr_pct = Column(Float, nullable=True)
    max_drawdown_pct = Column(Float, nullable=True)
    win_rate_pct = Column(Float, nullable=True)
    profit_factor = Column(Float, nullable=True)
    sharpe_ratio = Column(Float, nullable=True)
    total_trades = Column(Integer, default=0, nullable=False)
    winning_trades = Column(Integer, default=0, nullable=False)
    losing_trades = Column(Integer, default=0, nullable=False)
    equity_curve_json = Column(JSON, nullable=False, default=list)
    trades_json = Column(JSON, nullable=False, default=list)
    parameters_json = Column(JSON, nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    user = relationship("User", back_populates="backtests")


class FinalSignal(Base):
    __tablename__ = "final_signals"
    __table_args__ = (
        Index("ix_final_signals_symbol_time", "symbol", "generated_at"),
    )

    id = Column(Integer, primary_key=True, index=True)
    stock_id = Column(Integer, ForeignKey("stocks.id", ondelete="SET NULL"), nullable=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    symbol = Column(String(32), nullable=False, index=True)
    final_decision = Column(String(24), nullable=False, index=True)  # BUY | SELL | HOLD | INSUFFICIENT_DATA
    confidence_score = Column(Float, default=0.0, nullable=False)
    agreement_level = Column(String(32), nullable=False)  # Strong Agreement | Partial | Conflicted | Insufficient Data
    user_rules_signal = Column(String(24), nullable=True)
    predefined_signal = Column(String(24), nullable=True)
    ml_signal = Column(String(24), nullable=True)
    strategy_breakdown = Column(JSON, nullable=False, default=list)
    ml_summary = Column(JSON, nullable=True)
    reasons = Column(JSON, nullable=False, default=list)
    warnings = Column(JSON, nullable=False, default=list)
    conflict_rule_applied = Column(String(64), nullable=True)
    data_source = Column(String(64), nullable=True)
    data_timestamp = Column(DateTime(timezone=True), nullable=True)
    generated_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class AIExplanationHistory(Base):
    __tablename__ = "ai_explanation_history"

    id = Column(Integer, primary_key=True, index=True)
    stock_id = Column(Integer, ForeignKey("stocks.id", ondelete="SET NULL"), nullable=True, index=True)
    final_signal_id = Column(Integer, ForeignKey("final_signals.id", ondelete="SET NULL"), nullable=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    symbol = Column(String(32), nullable=False, index=True)
    decision = Column(String(24), nullable=False)
    provider = Column(String(48), nullable=False)  # openai | gemini | anthropic | grounded-local
    model_name = Column(String(80), nullable=False)
    is_llm_generated = Column(Boolean, default=False, nullable=False)
    explanation_text = Column(Text, nullable=False)
    factual_summary = Column(JSON, nullable=True)
    satisfied_conditions = Column(JSON, default=list, nullable=True)
    failed_conditions = Column(JSON, default=list, nullable=True)
    weak_conditions = Column(JSON, default=list, nullable=True)
    ml_interpretation = Column(Text, nullable=True)
    improvement_suggestions = Column(JSON, default=list, nullable=True)
    backtest_summary = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class Watchlist(Base):
    __tablename__ = "watchlists"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(120), nullable=False, default="My Watchlist")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    user = relationship("User", back_populates="watchlists")
    items = relationship("WatchlistItem", back_populates="watchlist", cascade="all, delete-orphan")


class WatchlistItem(Base):
    __tablename__ = "watchlist_items"
    __table_args__ = (
        UniqueConstraint("watchlist_id", "stock_symbol", name="uq_watchlist_symbol"),
    )

    id = Column(Integer, primary_key=True, index=True)
    watchlist_id = Column(Integer, ForeignKey("watchlists.id", ondelete="CASCADE"), nullable=False, index=True)
    stock_symbol = Column(String(40), nullable=False)
    company_name = Column(String(255), nullable=True)
    added_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    watchlist = relationship("Watchlist", back_populates="items")


class AlertRule(Base):
    __tablename__ = "alert_rules"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    symbol = Column(String(32), nullable=False, index=True)
    alert_type = Column(String(32), nullable=False)  # price | signal | indicator
    condition_operator = Column(String(8), nullable=True)  # >, <, >=, <=, ==
    threshold_value = Column(Float, nullable=True)
    target_signal = Column(String(24), nullable=True)  # BUY | SELL | HOLD
    indicator = Column(String(48), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    last_triggered_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    user = relationship("User", back_populates="alerts")


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(200), nullable=False)
    message = Column(Text, nullable=False)
    notification_type = Column(String(32), default="info", nullable=False)  # signal | price | alert | system
    symbol = Column(String(32), nullable=True, index=True)
    is_read = Column(Boolean, default=False, nullable=False, index=True)
    metadata_json = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    user = relationship("User", back_populates="notifications")


class SystemLog(Base):
    __tablename__ = "system_logs"

    id = Column(Integer, primary_key=True, index=True)
    level = Column(String(16), default="INFO", nullable=False, index=True)
    module = Column(String(80), nullable=False, index=True)
    event = Column(String(120), nullable=False)
    message = Column(Text, nullable=False)
    details_json = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
