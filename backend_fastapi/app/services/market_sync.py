import logging
from datetime import date, datetime, timezone
from typing import Dict, List, Optional
import pandas as pd
from sqlalchemy.orm import Session

from app.models import FundamentalData, MarketData, Stock, SystemLog
from app.providers.base import normalize_nse_symbol, to_yahoo_symbol
from app.providers.manager import market_data_manager
from app.providers.nse_universe import fetch_nse_equity_universe
from app.services.indicators import extract_latest_indicator_snapshot

logger = logging.getLogger(__name__)


def log_system_event(db: Session, module: str, event: str, message: str, level: str = "INFO", details: Optional[dict] = None):
    try:
        db.add(SystemLog(level=level, module=module, event=event, message=message, details_json=details))
        db.commit()
    except Exception:
        db.rollback()


def sync_nse_universe(db: Session, limit: int = 0) -> Dict:
    """Fetch official NSE equity list and upsert into `stocks` table."""
    items, source = fetch_nse_equity_universe()
    if not items:
        log_system_event(db, "market_sync", "nse_universe_failed", "No NSE equities fetched.", level="ERROR")
        return {"synced": 0, "inserted": 0, "updated": 0, "source": source}

    if limit and limit > 0:
        items = items[:limit]

    existing_map = {s.symbol: s for s in db.query(Stock).all()}
    inserted = 0
    updated = 0
    now = datetime.now(timezone.utc)

    for row in items:
        sym = row["symbol"]
        if sym in existing_map:
            stock = existing_map[sym]
            stock.company_name = row["company_name"]
            stock.isin = row["isin"] or stock.isin
            stock.series = row["series"]
            stock.listing_date = row["listing_date"] or stock.listing_date
            stock.is_active = True
            stock.data_source = source
            stock.last_updated = now
            updated += 1
        else:
            stock = Stock(
                symbol=sym,
                yahoo_symbol=row["yahoo_symbol"],
                company_name=row["company_name"],
                isin=row["isin"],
                exchange="NSE",
                series=row["series"],
                listing_date=row["listing_date"],
                is_active=True,
                data_source=source,
                last_updated=now,
            )
            db.add(stock)
            inserted += 1

    db.commit()
    log_system_event(
        db,
        "market_sync",
        "nse_universe_synced",
        f"Synced {len(items)} NSE equities (inserted={inserted}, updated={updated}) from {source}",
        details={"source": source, "inserted": inserted, "updated": updated, "total": len(items)},
    )
    return {"synced": len(items), "inserted": inserted, "updated": updated, "source": source}


def get_or_create_stock(db: Session, symbol: str) -> Stock:
    norm = normalize_nse_symbol(symbol)
    stock = db.query(Stock).filter(Stock.symbol == norm).first()
    if stock:
        return stock
    stock = Stock(
        symbol=norm,
        yahoo_symbol=to_yahoo_symbol(norm),
        company_name=norm,
        exchange="NSE",
        series="EQ",
        is_active=True,
        data_source="on_demand",
    )
    db.add(stock)
    db.commit()
    db.refresh(stock)
    return stock


def sync_stock_history(db: Session, symbol: str, period: str = "2y", force_refresh: bool = False) -> tuple[Stock, int, str]:
    """Fetch historical OHLCV bars from market data provider and upsert into `market_data`."""
    stock = get_or_create_stock(db, symbol)
    bars, source = market_data_manager.get_history(stock.symbol, period=period, interval="1d", force_refresh=force_refresh)
    if not bars:
        return stock, 0, source

    existing_dates = {
        r.trade_date: r
        for r in db.query(MarketData).filter(MarketData.stock_id == stock.id).all()
    }
    now = datetime.now(timezone.utc)
    count = 0
    for bar in bars:
        try:
            td = date.fromisoformat(bar.trade_date)
        except ValueError:
            continue
        if td in existing_dates:
            rec = existing_dates[td]
            rec.open = bar.open
            rec.high = bar.high
            rec.low = bar.low
            rec.close = bar.close
            rec.adj_close = bar.adj_close
            rec.volume = bar.volume
            rec.data_source = source
            rec.fetched_at = now
        else:
            db.add(
                MarketData(
                    stock_id=stock.id,
                    trade_date=td,
                    open=bar.open,
                    high=bar.high,
                    low=bar.low,
                    close=bar.close,
                    adj_close=bar.adj_close,
                    volume=bar.volume,
                    data_source=source,
                    fetched_at=now,
                )
            )
            count += 1
    stock.last_updated = now
    db.commit()
    return stock, len(bars), source


def get_history_dataframe(db: Session, stock: Stock, start_date: Optional[date] = None, end_date: Optional[date] = None) -> pd.DataFrame:
    q = db.query(MarketData).filter(MarketData.stock_id == stock.id)
    if start_date:
        q = q.filter(MarketData.trade_date >= start_date)
    if end_date:
        q = q.filter(MarketData.trade_date <= end_date)
    rows = q.order_by(MarketData.trade_date.asc()).all()
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(
        [
            {
                "trade_date": r.trade_date,
                "open": r.open,
                "high": r.high,
                "low": r.low,
                "close": r.close,
                "adj_close": r.adj_close,
                "volume": r.volume,
            }
            for r in rows
        ]
    )


def sync_stock_full(db: Session, symbol: str, period: str = "2y", force_refresh: bool = False) -> Optional[FundamentalData]:
    """
    Sync historical OHLCV, compute technical indicators & returns, fetch fundamentals,
    and persist latest snapshot into `fundamental_data`.
    """
    stock, bar_count, hist_source = sync_stock_history(db, symbol, period=period, force_refresh=force_refresh)
    df = get_history_dataframe(db, stock)
    tech = extract_latest_indicator_snapshot(df)

    snap = market_data_manager.get_fundamentals(stock.symbol, force_refresh=force_refresh)
    if snap is None and not tech:
        return None

    now = datetime.now(timezone.utc)
    if snap:
        if snap.company_name and (stock.company_name == stock.symbol or not stock.company_name):
            stock.company_name = snap.company_name
        if snap.sector:
            stock.sector = snap.sector
        if snap.industry:
            stock.industry = snap.industry
        stock.last_updated = now

    today = date.today()
    rec = (
        db.query(FundamentalData)
        .filter(FundamentalData.stock_id == stock.id, FundamentalData.as_of_date == today)
        .first()
    )
    if not rec:
        rec = FundamentalData(stock_id=stock.id, as_of_date=today)
        db.add(rec)

    price = (snap.current_price if snap else None) or tech.get("close")
    rec.current_price = price
    rec.previous_close = (snap.previous_close if snap else None) or (
        float(df.iloc[-2]["close"]) if len(df) >= 2 and pd.notna(df.iloc[-2]["close"]) else None
    )
    rec.day_open = (snap.day_open if snap else None) or tech.get("open")
    rec.day_high = (snap.day_high if snap else None) or tech.get("high")
    rec.day_low = (snap.day_low if snap else None) or tech.get("low")
    rec.volume = (snap.volume if snap else None) or tech.get("volume")
    if snap:
        rec.avg_volume = snap.avg_volume
        rec.market_cap = snap.market_cap
        rec.pe_ratio = snap.pe_ratio
        rec.forward_pe = snap.forward_pe
        rec.pb_ratio = snap.pb_ratio
        rec.roe = snap.roe
        rec.roi = snap.roi
        rec.eps = snap.eps
        rec.dividend_yield = snap.dividend_yield
        rec.debt_to_equity = snap.debt_to_equity
        rec.revenue_growth = snap.revenue_growth
        rec.earnings_growth = snap.earnings_growth
        rec.profit_margin = snap.profit_margin
        rec.beta = snap.beta
        rec.week_52_high = snap.week_52_high
        rec.week_52_low = snap.week_52_low

    # Calculated returns & technical indicators
    rec.return_1d = tech.get("return_1d")
    rec.return_1w = tech.get("return_1w")
    rec.return_1m = tech.get("return_1m")
    rec.return_1y = tech.get("return_1y")
    rec.rsi_14 = tech.get("rsi_14")
    rec.macd = tech.get("macd")
    rec.macd_signal = tech.get("macd_signal")
    rec.sma_20 = tech.get("sma_20")
    rec.sma_50 = tech.get("sma_50")
    rec.sma_200 = tech.get("sma_200")
    rec.ema_20 = tech.get("ema_20")
    rec.bb_upper = tech.get("bb_upper")
    rec.bb_lower = tech.get("bb_lower")
    rec.volatility_20d = tech.get("volatility_20d")
    rec.data_source = snap.data_source if snap else hist_source
    rec.fetched_at = now

    db.commit()
    db.refresh(rec)
    return rec


def get_latest_fundamental(db: Session, stock: Stock) -> Optional[FundamentalData]:
    return (
        db.query(FundamentalData)
        .filter(FundamentalData.stock_id == stock.id)
        .order_by(FundamentalData.as_of_date.desc(), FundamentalData.fetched_at.desc())
        .first()
    )


def build_feature_dict(db: Session, stock: Stock, refresh_if_missing: bool = True) -> tuple[Dict[str, Optional[float]], Optional[str], Optional[datetime]]:
    """Build combined fundamental + technical indicator dictionary for rule evaluation & ML."""
    fund = get_latest_fundamental(db, stock)
    if fund is None and refresh_if_missing:
        fund = sync_stock_full(db, stock.symbol, period="2y")

    df = get_history_dataframe(db, stock)
    if df.empty and refresh_if_missing:
        sync_stock_history(db, stock.symbol, period="2y")
        df = get_history_dataframe(db, stock)

    tech = extract_latest_indicator_snapshot(df) if not df.empty else {}
    data: Dict[str, Optional[float]] = dict(tech)

    source = None
    timestamp = None
    if fund:
        source = fund.data_source
        timestamp = fund.fetched_at
        fund_fields = [
            "current_price", "previous_close", "day_open", "day_high", "day_low",
            "volume", "avg_volume", "market_cap", "pe_ratio", "forward_pe", "pb_ratio",
            "roe", "roi", "eps", "dividend_yield", "debt_to_equity",
            "revenue_growth", "earnings_growth", "profit_margin", "beta",
            "week_52_high", "week_52_low", "return_1d", "return_1w", "return_1m", "return_1y",
            "rsi_14", "macd", "macd_signal", "sma_20", "sma_50", "sma_200", "ema_20",
            "bb_upper", "bb_lower", "volatility_20d",
        ]
        for f in fund_fields:
            val = getattr(fund, f, None)
            if val is not None:
                data[f] = val
    elif not df.empty:
        source = "market_data_db"
        data["current_price"] = tech.get("close")

    return data, source, timestamp
