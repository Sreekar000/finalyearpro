import logging
import threading
import time
from typing import Dict, List, Optional, Tuple

from app.config import settings
from app.providers.alphavantage_provider import AlphaVantageProvider
from app.providers.base import (
    FundamentalSnapshot,
    MarketDataProvider,
    OHLCVBar,
    QuoteData,
    normalize_nse_symbol,
)
from app.providers.twelvedata_provider import TwelveDataProvider
from app.providers.yfinance_provider import YFinanceProvider

logger = logging.getLogger(__name__)


class TTLCache:
    """Thread-safe in-memory TTL cache to reduce external API calls."""

    def __init__(self, ttl_seconds: int = 300):
        self.ttl = ttl_seconds
        self._store: Dict[str, Tuple[float, object]] = {}
        self._lock = threading.Lock()

    def get(self, key: str):
        with self._lock:
            entry = self._store.get(key)
            if not entry:
                return None
            expires_at, value = entry
            if time.monotonic() > expires_at:
                del self._store[key]
                return None
            return value

    def set(self, key: str, value: object, ttl: Optional[int] = None):
        with self._lock:
            self._store[key] = (time.monotonic() + (ttl or self.ttl), value)

    def clear(self):
        with self._lock:
            self._store.clear()


class MarketDataManager:
    """Coordinates modular market-data providers with caching and ordered fallback."""

    def __init__(self):
        self.cache = TTLCache(ttl_seconds=settings.MARKET_DATA_CACHE_TTL_SECONDS)
        self.yfinance = YFinanceProvider()
        self.twelvedata = TwelveDataProvider()
        self.alphavantage = AlphaVantageProvider()
        self._providers: Dict[str, MarketDataProvider] = {
            "yfinance": self.yfinance,
            "twelvedata": self.twelvedata,
            "alphavantage": self.alphavantage,
        }

    def get_ordered_providers(self) -> List[MarketDataProvider]:
        primary = settings.MARKET_DATA_PRIMARY.lower().strip()
        ordered: List[MarketDataProvider] = []
        if primary in self._providers and self._providers[primary].is_available():
            ordered.append(self._providers[primary])
        for name, prov in self._providers.items():
            if name != primary and prov.is_available():
                ordered.append(prov)
        return ordered

    def get_provider_status(self) -> List[Dict]:
        return [
            {
                "name": name,
                "configured": prov.is_available(),
                "is_primary": name == settings.MARKET_DATA_PRIMARY.lower(),
            }
            for name, prov in self._providers.items()
        ]

    def get_quote(self, symbol: str, force_refresh: bool = False) -> Optional[QuoteData]:
        norm = normalize_nse_symbol(symbol)
        cache_key = f"quote:{norm}"
        if not force_refresh:
            cached = self.cache.get(cache_key)
            if cached is not None:
                return cached
        for prov in self.get_ordered_providers():
            quote = prov.get_quote(symbol)
            if quote and quote.current_price is not None:
                self.cache.set(cache_key, quote, ttl=60)
                return quote
        return None

    def get_batch_quotes(self, symbols: List[str]) -> Dict[str, QuoteData]:
        norm_map = {normalize_nse_symbol(s): s for s in symbols if s}
        result: Dict[str, QuoteData] = {}
        missing: List[str] = []
        for norm in norm_map:
            cached = self.cache.get(f"quote:{norm}")
            if cached is not None:
                result[norm] = cached
            else:
                missing.append(norm)
        if missing:
            fetched = self.yfinance.get_batch_quotes(missing)
            for norm, quote in fetched.items():
                self.cache.set(f"quote:{norm}", quote, ttl=60)
                result[norm] = quote
        return result

    def get_fundamentals(self, symbol: str, force_refresh: bool = False) -> Optional[FundamentalSnapshot]:
        norm = normalize_nse_symbol(symbol)
        cache_key = f"fund:{norm}"
        if not force_refresh:
            cached = self.cache.get(cache_key)
            if cached is not None:
                return cached
        for prov in self.get_ordered_providers():
            snap = prov.get_fundamentals(symbol)
            if snap is not None:
                self.cache.set(cache_key, snap, ttl=settings.MARKET_DATA_CACHE_TTL_SECONDS)
                return snap
        return None

    def get_history(
        self, symbol: str, period: str = "1y", interval: str = "1d", force_refresh: bool = False
    ) -> Tuple[List[OHLCVBar], str]:
        norm = normalize_nse_symbol(symbol)
        cache_key = f"hist:{norm}:{period}:{interval}"
        if not force_refresh:
            cached = self.cache.get(cache_key)
            if cached is not None:
                return cached
        for prov in self.get_ordered_providers():
            bars = prov.get_history(symbol, period=period, interval=interval)
            if bars:
                payload = (bars, prov.name)
                self.cache.set(cache_key, payload, ttl=settings.MARKET_DATA_CACHE_TTL_SECONDS)
                return payload
        return [], "unavailable"


market_data_manager = MarketDataManager()
