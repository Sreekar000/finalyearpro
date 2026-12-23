import logging
from datetime import datetime, timezone
from typing import List, Optional
import requests

from app.config import settings
from app.providers.base import (
    FundamentalSnapshot,
    MarketDataProvider,
    OHLCVBar,
    QuoteData,
    normalize_nse_symbol,
)

logger = logging.getLogger(__name__)


class TwelveDataProvider(MarketDataProvider):
    """Optional Twelve Data API provider (requires TWELVE_DATA_API_KEY env var)."""

    name = "twelvedata"
    BASE_URL = "https://api.twelvedata.com"

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = (api_key if api_key is not None else settings.TWELVE_DATA_API_KEY).strip()

    def is_available(self) -> bool:
        return bool(self.api_key)

    def _to_td_symbol(self, symbol: str) -> str:
        return f"{normalize_nse_symbol(symbol)}:NSE"

    def get_quote(self, symbol: str) -> Optional[QuoteData]:
        if not self.is_available():
            return None
        base_sym = normalize_nse_symbol(symbol)
        try:
            resp = requests.get(
                f"{self.BASE_URL}/quote",
                params={"symbol": self._to_td_symbol(symbol), "apikey": self.api_key},
                timeout=10,
            )
            data = resp.json()
            if data.get("status") == "error" or not data.get("close"):
                return None
            return QuoteData(
                symbol=base_sym,
                current_price=float(data["close"]),
                previous_close=float(data["previous_close"]) if data.get("previous_close") else None,
                day_open=float(data["open"]) if data.get("open") else None,
                day_high=float(data["high"]) if data.get("high") else None,
                day_low=float(data["low"]) if data.get("low") else None,
                volume=float(data["volume"]) if data.get("volume") else None,
                change=float(data["change"]) if data.get("change") else None,
                change_percent=float(data["percent_change"]) if data.get("percent_change") else None,
                data_source=self.name,
                fetched_at=datetime.now(timezone.utc),
            )
        except Exception as exc:
            logger.warning("TwelveData quote failed for %s: %s", base_sym, exc)
            return None

    def get_fundamentals(self, symbol: str) -> Optional[FundamentalSnapshot]:
        # Twelve Data fundamentals require paid plans; return None cleanly so fallback handles it.
        return None

    def get_history(self, symbol: str, period: str = "1y", interval: str = "1d") -> List[OHLCVBar]:
        if not self.is_available():
            return []
        outputsize_map = {"1m": 30, "3m": 90, "6m": 180, "1y": 365, "2y": 730, "5y": 1500}
        outputsize = outputsize_map.get(period, 365)
        td_interval = {"1d": "1day", "1wk": "1week", "1mo": "1month"}.get(interval, "1day")
        try:
            resp = requests.get(
                f"{self.BASE_URL}/time_series",
                params={
                    "symbol": self._to_td_symbol(symbol),
                    "interval": td_interval,
                    "outputsize": outputsize,
                    "apikey": self.api_key,
                },
                timeout=15,
            )
            data = resp.json()
            if data.get("status") != "ok" or not data.get("values"):
                return []
            bars: List[OHLCVBar] = []
            for row in reversed(data["values"]):
                bars.append(
                    OHLCVBar(
                        trade_date=row["datetime"][:10],
                        open=float(row["open"]),
                        high=float(row["high"]),
                        low=float(row["low"]),
                        close=float(row["close"]),
                        adj_close=float(row["close"]),
                        volume=float(row.get("volume", 0) or 0),
                    )
                )
            return bars
        except Exception as exc:
            logger.warning("TwelveData history failed for %s: %s", symbol, exc)
            return []
