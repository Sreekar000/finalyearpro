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


class AlphaVantageProvider(MarketDataProvider):
    """Optional Alpha Vantage provider (requires ALPHA_VANTAGE_API_KEY env var)."""

    name = "alphavantage"
    BASE_URL = "https://www.alphavantage.co/query"

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = (api_key if api_key is not None else settings.ALPHA_VANTAGE_API_KEY).strip()

    def is_available(self) -> bool:
        return bool(self.api_key)

    def _to_av_symbol(self, symbol: str) -> str:
        return f"{normalize_nse_symbol(symbol)}.NSE"

    def get_quote(self, symbol: str) -> Optional[QuoteData]:
        if not self.is_available():
            return None
        base_sym = normalize_nse_symbol(symbol)
        try:
            resp = requests.get(
                self.BASE_URL,
                params={"function": "GLOBAL_QUOTE", "symbol": self._to_av_symbol(symbol), "apikey": self.api_key},
                timeout=10,
            )
            q = resp.json().get("Global Quote", {})
            if not q or not q.get("05. price"):
                return None
            return QuoteData(
                symbol=base_sym,
                current_price=float(q["05. price"]),
                previous_close=float(q["08. previous close"]) if q.get("08. previous close") else None,
                day_open=float(q["02. open"]) if q.get("02. open") else None,
                day_high=float(q["03. high"]) if q.get("03. high") else None,
                day_low=float(q["04. low"]) if q.get("04. low") else None,
                volume=float(q["06. volume"]) if q.get("06. volume") else None,
                change=float(q["09. change"]) if q.get("09. change") else None,
                change_percent=float(q["10. change percent"].replace("%", "")) if q.get("10. change percent") else None,
                data_source=self.name,
                fetched_at=datetime.now(timezone.utc),
            )
        except Exception as exc:
            logger.warning("AlphaVantage quote failed for %s: %s", base_sym, exc)
            return None

    def get_fundamentals(self, symbol: str) -> Optional[FundamentalSnapshot]:
        if not self.is_available():
            return None
        base_sym = normalize_nse_symbol(symbol)
        try:
            resp = requests.get(
                self.BASE_URL,
                params={"function": "OVERVIEW", "symbol": self._to_av_symbol(symbol), "apikey": self.api_key},
                timeout=10,
            )
            d = resp.json()
            if not d or not d.get("Symbol"):
                return None

            def _f(k, mul=1.0):
                val = d.get(k)
                if val in (None, "", "None", "-"):
                    return None
                try:
                    return round(float(val) * mul, 4)
                except ValueError:
                    return None

            return FundamentalSnapshot(
                symbol=base_sym,
                company_name=d.get("Name"),
                sector=d.get("Sector"),
                industry=d.get("Industry"),
                market_cap=_f("MarketCapitalization"),
                pe_ratio=_f("PERatio"),
                forward_pe=_f("ForwardPE"),
                pb_ratio=_f("PriceToBookRatio"),
                roe=_f("ReturnOnEquityTTM", 100.0),
                roi=_f("ReturnOnAssetsTTM", 100.0),
                eps=_f("EPS"),
                dividend_yield=_f("DividendYield", 100.0),
                profit_margin=_f("ProfitMargin", 100.0),
                beta=_f("Beta"),
                week_52_high=_f("52WeekHigh"),
                week_52_low=_f("52WeekLow"),
                data_source=self.name,
                fetched_at=datetime.now(timezone.utc),
            )
        except Exception as exc:
            logger.warning("AlphaVantage fundamentals failed for %s: %s", base_sym, exc)
            return None

    def get_history(self, symbol: str, period: str = "1y", interval: str = "1d") -> List[OHLCVBar]:
        if not self.is_available():
            return []
        outputsize = "full" if period in ("2y", "5y", "max") else "compact"
        try:
            resp = requests.get(
                self.BASE_URL,
                params={
                    "function": "TIME_SERIES_DAILY_ADJUSTED",
                    "symbol": self._to_av_symbol(symbol),
                    "outputsize": outputsize,
                    "apikey": self.api_key,
                },
                timeout=15,
            )
            ts = resp.json().get("Time Series (Daily)", {})
            if not ts:
                return []
            bars: List[OHLCVBar] = []
            for dt_str in sorted(ts.keys()):
                row = ts[dt_str]
                bars.append(
                    OHLCVBar(
                        trade_date=dt_str,
                        open=float(row["1. open"]),
                        high=float(row["2. high"]),
                        low=float(row["3. low"]),
                        close=float(row["4. close"]),
                        adj_close=float(row.get("5. adjusted close", row["4. close"])),
                        volume=float(row.get("6. volume", 0)),
                    )
                )
            return bars
        except Exception as exc:
            logger.warning("AlphaVantage history failed for %s: %s", symbol, exc)
            return []
