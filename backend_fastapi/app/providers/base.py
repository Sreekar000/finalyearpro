from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


@dataclass
class QuoteData:
    symbol: str
    current_price: Optional[float] = None
    previous_close: Optional[float] = None
    day_open: Optional[float] = None
    day_high: Optional[float] = None
    day_low: Optional[float] = None
    volume: Optional[float] = None
    avg_volume: Optional[float] = None
    change: Optional[float] = None
    change_percent: Optional[float] = None
    data_source: str = "unknown"
    fetched_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class FundamentalSnapshot:
    symbol: str
    company_name: Optional[str] = None
    sector: Optional[str] = None
    industry: Optional[str] = None
    current_price: Optional[float] = None
    previous_close: Optional[float] = None
    day_open: Optional[float] = None
    day_high: Optional[float] = None
    day_low: Optional[float] = None
    volume: Optional[float] = None
    avg_volume: Optional[float] = None
    market_cap: Optional[float] = None
    pe_ratio: Optional[float] = None
    forward_pe: Optional[float] = None
    pb_ratio: Optional[float] = None
    roe: Optional[float] = None
    roi: Optional[float] = None
    eps: Optional[float] = None
    dividend_yield: Optional[float] = None
    debt_to_equity: Optional[float] = None
    revenue_growth: Optional[float] = None
    earnings_growth: Optional[float] = None
    profit_margin: Optional[float] = None
    beta: Optional[float] = None
    week_52_high: Optional[float] = None
    week_52_low: Optional[float] = None
    raw_meta: Dict[str, Any] = field(default_factory=dict)
    data_source: str = "unknown"
    fetched_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class OHLCVBar:
    trade_date: str  # YYYY-MM-DD
    open: Optional[float]
    high: Optional[float]
    low: Optional[float]
    close: Optional[float]
    adj_close: Optional[float]
    volume: Optional[float]


class MarketDataProvider(ABC):
    """Abstract base class so market-data providers can be swapped cleanly."""

    name: str = "base"

    @abstractmethod
    def is_available(self) -> bool:
        """Return True if the provider is configured and ready."""

    @abstractmethod
    def get_quote(self, symbol: str) -> Optional[QuoteData]:
        """Fetch real-time/latest quote for an NSE symbol."""

    @abstractmethod
    def get_fundamentals(self, symbol: str) -> Optional[FundamentalSnapshot]:
        """Fetch fundamental metrics for an NSE symbol."""

    @abstractmethod
    def get_history(self, symbol: str, period: str = "1y", interval: str = "1d") -> List[OHLCVBar]:
        """Fetch historical OHLCV bars."""


def normalize_nse_symbol(symbol: str) -> str:
    """Return bare uppercase NSE symbol without .NS / .BO suffix (unless index)."""
    s = (symbol or "").strip().upper()
    if s.startswith("^"):
        return s
    if s.endswith(".NS") or s.endswith(".BO"):
        s = s[:-3]
    return s


def to_yahoo_symbol(symbol: str) -> str:
    """Return Yahoo Finance ticker format for NSE equities (or index passthrough)."""
    s = (symbol or "").strip().upper()
    if s.startswith("^") or s.endswith(".NS") or s.endswith(".BO"):
        return s
    return f"{s}.NS"
