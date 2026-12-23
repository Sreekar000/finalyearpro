import logging
from datetime import datetime, timezone
from typing import Any, List, Optional
import math
import yfinance as yf

from app.providers.base import (
    FundamentalSnapshot,
    MarketDataProvider,
    OHLCVBar,
    QuoteData,
    normalize_nse_symbol,
    to_yahoo_symbol,
)

logger = logging.getLogger(__name__)


def _safe_float(value: Any, multiply_100: bool = False) -> Optional[float]:
    if value is None:
        return None
    try:
        v = float(value)
        if math.isnan(v) or math.isinf(v):
            return None
        return round(v * 100.0, 4) if multiply_100 else round(v, 4)
    except (TypeError, ValueError):
        return None


class YFinanceProvider(MarketDataProvider):
    """Primary zero-key market data provider backed by Yahoo Finance (NSE `.NS` symbols)."""

    name = "yfinance"

    def is_available(self) -> bool:
        return True

    def get_quote(self, symbol: str) -> Optional[QuoteData]:
        ys = to_yahoo_symbol(symbol)
        base_sym = normalize_nse_symbol(symbol)
        try:
            ticker = yf.Ticker(ys)
            fast = getattr(ticker, "fast_info", None)
            price = None
            prev_close = None
            day_open = None
            day_high = None
            day_low = None
            volume = None
            if fast is not None:
                try:
                    price = _safe_float(fast.get("lastPrice"))
                    prev_close = _safe_float(fast.get("previousClose"))
                    day_open = _safe_float(fast.get("open"))
                    day_high = _safe_float(fast.get("dayHigh"))
                    day_low = _safe_float(fast.get("dayLow"))
                    volume = _safe_float(fast.get("lastVolume"))
                except Exception:
                    pass

            if price is None:
                hist = ticker.history(period="5d", interval="1d", auto_adjust=False)
                if hist is None or hist.empty:
                    return None
                last = hist.iloc[-1]
                price = _safe_float(last.get("Close"))
                day_open = _safe_float(last.get("Open"))
                day_high = _safe_float(last.get("High"))
                day_low = _safe_float(last.get("Low"))
                volume = _safe_float(last.get("Volume"))
                if len(hist) >= 2:
                    prev_close = _safe_float(hist.iloc[-2].get("Close"))

            if price is None:
                return None

            change = None
            change_pct = None
            if prev_close and prev_close > 0:
                change = round(price - prev_close, 4)
                change_pct = round((change / prev_close) * 100.0, 4)

            return QuoteData(
                symbol=base_sym,
                current_price=price,
                previous_close=prev_close,
                day_open=day_open,
                day_high=day_high,
                day_low=day_low,
                volume=volume,
                change=change,
                change_percent=change_pct,
                data_source=self.name,
                fetched_at=datetime.now(timezone.utc),
            )
        except Exception as exc:
            logger.warning("yfinance quote failed for %s: %s", ys, exc)
            return None

    def get_fundamentals(self, symbol: str) -> Optional[FundamentalSnapshot]:
        ys = to_yahoo_symbol(symbol)
        base_sym = normalize_nse_symbol(symbol)
        try:
            ticker = yf.Ticker(ys)
            info = ticker.info or {}
            if not info or (
                info.get("regularMarketPrice") is None
                and info.get("currentPrice") is None
                and info.get("previousClose") is None
                and info.get("marketCap") is None
            ):
                return None

            price = _safe_float(info.get("currentPrice") or info.get("regularMarketPrice"))
            # yfinance sometimes returns dividendYield already in percentage (e.g. 1.25) or decimal (0.0125)
            div_raw = _safe_float(info.get("dividendYield"))
            div_yield = None
            if div_raw is not None:
                # In yfinance >=0.2.50+, dividendYield can be percentage (0.45 means 0.45%)
                # Check trailingAnnualDividendYield if present for disambiguation
                t_div = _safe_float(info.get("trailingAnnualDividendYield"))
                if t_div is not None and 0 < t_div < 0.25:
                    div_yield = round(t_div * 100.0, 4)
                else:
                    div_yield = round(div_raw * 100.0, 4) if div_raw < 0.2 else round(div_raw, 4)

            roe = _safe_float(info.get("returnOnEquity"), multiply_100=True)
            roi = _safe_float(info.get("returnOnAssets"), multiply_100=True)
            rev_growth = _safe_float(info.get("revenueGrowth"), multiply_100=True)
            earn_growth = _safe_float(info.get("earningsGrowth"), multiply_100=True)
            profit_margin = _safe_float(info.get("profitMargins"), multiply_100=True)

            return FundamentalSnapshot(
                symbol=base_sym,
                company_name=info.get("longName") or info.get("shortName"),
                sector=info.get("sector"),
                industry=info.get("industry"),
                current_price=price,
                previous_close=_safe_float(info.get("previousClose") or info.get("regularMarketPreviousClose")),
                day_open=_safe_float(info.get("open") or info.get("regularMarketOpen")),
                day_high=_safe_float(info.get("dayHigh") or info.get("regularMarketDayHigh")),
                day_low=_safe_float(info.get("dayLow") or info.get("regularMarketDayLow")),
                volume=_safe_float(info.get("volume") or info.get("regularMarketVolume")),
                avg_volume=_safe_float(info.get("averageVolume")),
                market_cap=_safe_float(info.get("marketCap")),
                pe_ratio=_safe_float(info.get("trailingPE")),
                forward_pe=_safe_float(info.get("forwardPE")),
                pb_ratio=_safe_float(info.get("priceToBook")),
                roe=roe,
                roi=roi,
                eps=_safe_float(info.get("trailingEps")),
                dividend_yield=div_yield,
                debt_to_equity=_safe_float(info.get("debtToEquity")),
                revenue_growth=rev_growth,
                earnings_growth=earn_growth,
                profit_margin=profit_margin,
                beta=_safe_float(info.get("beta")),
                week_52_high=_safe_float(info.get("fiftyTwoWeekHigh")),
                week_52_low=_safe_float(info.get("fiftyTwoWeekLow")),
                raw_meta={"currency": info.get("currency"), "exchange": info.get("exchange")},
                data_source=self.name,
                fetched_at=datetime.now(timezone.utc),
            )
        except Exception as exc:
            logger.warning("yfinance fundamentals failed for %s: %s", ys, exc)
            return None

    def get_history(self, symbol: str, period: str = "1y", interval: str = "1d") -> List[OHLCVBar]:
        ys = to_yahoo_symbol(symbol)
        try:
            ticker = yf.Ticker(ys)
            df = ticker.history(period=period, interval=interval, auto_adjust=False)
            if df is None or df.empty:
                return []
            bars: List[OHLCVBar] = []
            for idx, row in df.iterrows():
                close_v = _safe_float(row.get("Close"))
                if close_v is None:
                    continue
                date_str = idx.strftime("%Y-%m-%d") if hasattr(idx, "strftime") else str(idx)[:10]
                bars.append(
                    OHLCVBar(
                        trade_date=date_str,
                        open=_safe_float(row.get("Open")),
                        high=_safe_float(row.get("High")),
                        low=_safe_float(row.get("Low")),
                        close=close_v,
                        adj_close=_safe_float(row.get("Adj Close")) or close_v,
                        volume=_safe_float(row.get("Volume")),
                    )
                )
            return bars
        except Exception as exc:
            logger.warning("yfinance history failed for %s (%s): %s", ys, period, exc)
            return []

    def get_batch_quotes(self, symbols: List[str]) -> dict:
        """Fetch quotes for multiple symbols in one network round-trip where possible."""
        result = {}
        if not symbols:
            return result
        mapping = {to_yahoo_symbol(s): normalize_nse_symbol(s) for s in symbols}
        try:
            tickers_str = " ".join(mapping.keys())
            df = yf.download(
                tickers=tickers_str,
                period="5d",
                interval="1d",
                group_by="ticker",
                progress=False,
                threads=True,
                auto_adjust=False,
            )
            if df is None or df.empty:
                return result
            now = datetime.now(timezone.utc)
            if len(mapping) == 1:
                ys, base_sym = next(iter(mapping.items()))
                sub = df.dropna(subset=["Close"]) if "Close" in df.columns else df
                if not sub.empty:
                    last = sub.iloc[-1]
                    prev = sub.iloc[-2] if len(sub) >= 2 else None
                    price = _safe_float(last["Close"])
                    prev_close = _safe_float(prev["Close"]) if prev is not None else None
                    if price is not None:
                        chg = round(price - prev_close, 4) if prev_close else None
                        chg_p = round((chg / prev_close) * 100.0, 4) if (prev_close and chg is not None) else None
                        result[base_sym] = QuoteData(
                            symbol=base_sym,
                            current_price=price,
                            previous_close=prev_close,
                            day_open=_safe_float(last["Open"]),
                            day_high=_safe_float(last["High"]),
                            day_low=_safe_float(last["Low"]),
                            volume=_safe_float(last["Volume"]),
                            change=chg,
                            change_percent=chg_p,
                            data_source=self.name,
                            fetched_at=now,
                        )
            else:
                for ys, base_sym in mapping.items():
                    try:
                        if ys not in df.columns.get_level_values(0):
                            continue
                        sub = df[ys].dropna(subset=["Close"])
                        if sub.empty:
                            continue
                        last = sub.iloc[-1]
                        prev = sub.iloc[-2] if len(sub) >= 2 else None
                        price = _safe_float(last["Close"])
                        prev_close = _safe_float(prev["Close"]) if prev is not None else None
                        if price is None:
                            continue
                        chg = round(price - prev_close, 4) if prev_close else None
                        chg_p = round((chg / prev_close) * 100.0, 4) if (prev_close and chg is not None) else None
                        result[base_sym] = QuoteData(
                            symbol=base_sym,
                            current_price=price,
                            previous_close=prev_close,
                            day_open=_safe_float(last["Open"]),
                            day_high=_safe_float(last["High"]),
                            day_low=_safe_float(last["Low"]),
                            volume=_safe_float(last["Volume"]),
                            change=chg,
                            change_percent=chg_p,
                            data_source=self.name,
                            fetched_at=now,
                        )
                    except Exception:
                        continue
        except Exception as exc:
            logger.warning("yfinance batch download failed: %s", exc)
        return result
