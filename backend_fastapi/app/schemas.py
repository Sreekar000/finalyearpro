from datetime import date, datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, EmailStr, Field, ConfigDict


# ---------- Auth & User ----------
class SignupRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(..., min_length=6, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserSettingsUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=120)
    risk_profile: Optional[Literal["conservative", "moderate", "aggressive"]] = None
    conflict_resolution_mode: Optional[Literal["conservative", "weighted", "rules_first", "consensus"]] = None
    ml_weight: Optional[float] = Field(None, ge=0.0, le=1.0)
    user_rule_weight: Optional[float] = Field(None, ge=0.0, le=1.0)
    predefined_strategy_weight: Optional[float] = Field(None, ge=0.0, le=1.0)
    email_notifications: Optional[bool] = None
    scan_enabled: Optional[bool] = None


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    role: str
    balance: float
    risk_profile: str
    conflict_resolution_mode: str
    ml_weight: float
    user_rule_weight: float
    predefined_strategy_weight: float
    email_notifications: bool
    scan_enabled: bool
    created_at: datetime


class AuthResponse(BaseModel):
    token: str
    user: UserResponse


# ---------- Strategies ----------
ALLOWED_OPERATORS = Literal[">", "<", "==", ">=", "<="]
ALLOWED_LOGICAL = Literal["AND", "OR"]
ALLOWED_SIGNALS = Literal["BUY", "SELL", "HOLD"]


class ConditionInput(BaseModel):
    indicator: str = Field(..., min_length=1, max_length=64)
    operator: ALLOWED_OPERATORS
    value: float
    compare_to_indicator: Optional[str] = None
    connector: ALLOWED_LOGICAL = "AND"
    order_index: int = 0
    label: Optional[str] = None


class StrategyCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=160)
    description: Optional[str] = None
    signal_type: ALLOWED_SIGNALS = "BUY"
    logical_operator: ALLOWED_LOGICAL = "AND"
    is_active: bool = True
    apply_to_all: bool = True
    target_symbols: List[str] = Field(default_factory=list)
    conditions: List[ConditionInput] = Field(..., min_length=1)


class StrategyUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=160)
    description: Optional[str] = None
    signal_type: Optional[ALLOWED_SIGNALS] = None
    logical_operator: Optional[ALLOWED_LOGICAL] = None
    is_active: Optional[bool] = None
    apply_to_all: Optional[bool] = None
    target_symbols: Optional[List[str]] = None
    conditions: Optional[List[ConditionInput]] = None


class PredefinedStrategyUpdateRequest(BaseModel):
    is_enabled: Optional[bool] = None
    conditions_json: Optional[List[Dict[str, Any]]] = None
    logical_operator: Optional[ALLOWED_LOGICAL] = None


class EvaluateRequest(BaseModel):
    symbol: str
    strategy_type: Literal["custom", "predefined", "all"] = "all"
    strategy_id: Optional[int] = None
    predefined_code: Optional[str] = None
    refresh_data: bool = False


class CombineEvaluateRequest(BaseModel):
    symbols: List[str] = Field(..., min_length=1, max_length=50)
    custom_strategy_ids: List[int] = Field(default_factory=list)
    predefined_codes: List[str] = Field(default_factory=list)
    include_ml: bool = True
    refresh_data: bool = False


# ---------- Backtesting ----------
class BacktestRequest(BaseModel):
    symbol: str
    strategy_type: Literal["custom", "predefined"] = "predefined"
    strategy_id: Optional[int] = None
    predefined_code: Optional[str] = "ma_crossover"
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    initial_capital: float = Field(100000.0, gt=0)
    brokerage_pct: float = Field(0.05, ge=0, le=5)
    tax_pct: float = Field(0.10, ge=0, le=5)
    slippage_pct: float = Field(0.05, ge=0, le=5)
    benchmark_symbol: str = "^NSEI"


# ---------- ML ----------
class MLTrainRequest(BaseModel):
    symbols: Optional[List[str]] = None
    period: str = "2y"
    horizon_days: int = Field(5, ge=1, le=30)
    return_threshold_pct: float = Field(2.0, ge=0.0, le=20.0)
    algorithms: List[Literal["logistic_regression", "random_forest", "xgboost"]] = Field(
        default_factory=lambda: ["logistic_regression", "random_forest", "xgboost"]
    )


class MLPredictRequest(BaseModel):
    symbol: str
    model_id: Optional[int] = None


# ---------- Decision & Explanations ----------
class DecisionRequest(BaseModel):
    symbol: str
    conflict_resolution_mode: Optional[Literal["conservative", "weighted", "rules_first", "consensus"]] = None
    include_ml: bool = True
    refresh_data: bool = False
    generate_explanation: bool = False


class ExplanationRequest(BaseModel):
    symbol: str
    final_signal_id: Optional[int] = None
    use_llm: bool = True


# ---------- Watchlists ----------
class WatchlistCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)


class WatchlistItemAddRequest(BaseModel):
    stockSymbol: str
    companyName: Optional[str] = None


# ---------- Alerts ----------
class AlertCreateRequest(BaseModel):
    symbol: str
    alert_type: Literal["price", "signal", "indicator"]
    condition_operator: Optional[ALLOWED_OPERATORS] = None
    threshold_value: Optional[float] = None
    target_signal: Optional[ALLOWED_SIGNALS] = None
    indicator: Optional[str] = None
    is_active: bool = True


class AlertUpdateRequest(BaseModel):
    is_active: Optional[bool] = None
    condition_operator: Optional[ALLOWED_OPERATORS] = None
    threshold_value: Optional[float] = None
    target_signal: Optional[ALLOWED_SIGNALS] = None
