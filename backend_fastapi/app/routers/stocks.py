from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import asc, desc, func, or_
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import FinalSignal, FundamentalData, Stock
from app.providers.base import normalize_nse_symbol
from app.providers.manager import market_data_manager
from app.security import get_optional_user
from app.services.indicators import INDICATOR_CATALOG, compute_indicators_df
from app.services.market_sync import (
    get_history_dataframe,
    get_latest_fundamental,
    get_or_create_stock,
    sync_nse_universe,
    sync_stock_full,
    sync_stock_history,
)

router = APIRouter(prefix="/api/stocks", tags=["NSE Universe & Market Data"])


class BatchQuotesRequest(BaseModel):
    symbols: List[str]


def _serialize_stock_row(stock: Stock, fund: Optional[FundamentalData], sig: Optional[FinalSignal] = None) -> dict:
    return {
        "id": stock.id,
        "symbol": stock.symbol,
        "yahoo_symbol": stock.yahoo_symbol,
        "company_name": stock.company_name,
        "isin": stock.isin,
        "exchange": stock.exchange,
        "series": stock.series,
        "sector": stock.sector,
        "industry": stock.industry,
        "listing_date": stock.listing_date.isoformat() if stock.listing_date else None,
        "data_source": (fund.data_source if fund else stock.data_source),
        "last_updated": (fund.fetched_at if fund else stock.last_updated).isoformat() if (fund or stock.last_updated) else None,
        "current_price": fund.current_price if fund else None,
        "previous_close": fund.previous_close if fund else None,
        "volume": fund.volume if fund else None,
        "market_cap": fund.market_cap if fund else None,
        "pe_ratio": fund.pe_ratio if fund else None,
        "pb_ratio": fund.pb_ratio if fund else None,
        "roe": fund.roe if fund else None,
        "roi": fund.roi if fund else None,
        "eps": fund.eps if fund else None,
        "dividend_yield": fund.dividend_yield if fund else None,
        "return_1d": fund.return_1d if fund else None,
        "return_1w": fund.return_1w if fund else None,
        "return_1m": fund.return_1m if fund else None,
        "return_1y": fund.return_1y if fund else None,
        "rsi_14": fund.rsi_14 if fund else None,
        "sma_50": fund.sma_50 if fund else None,
        "sma_200": fund.sma_200 if fund else None,
        "volatility_20d": fund.volatility_20d if fund else None,
        "latest_signal": sig.final_decision if sig else None,
        "signal_confidence": sig.confidence_score if sig else None,
    }


def _latest_funds_map(db: Session, stock_ids: List[int]) -> dict[int, FundamentalData]:
    if not stock_ids:
        return {}
    sub = (
        db.query(FundamentalData.stock_id, func.max(FundamentalData.as_of_date).label("max_dt"))
        .filter(FundamentalData.stock_id.in_(stock_ids))
        .group_by(FundamentalData.stock_id)
        .subquery()
    )
    rows = (
        db.query(FundamentalData)
        .join(sub, (FundamentalData.stock_id == sub.c.stock_id) & (FundamentalData.as_of_date == sub.c.max_dt))
        .all()
    )
    return {r.stock_id: r for r in rows}


def _latest_signals_map(db: Session, symbols: List[str]) -> dict[str, FinalSignal]:
    if not symbols:
        return {}
    sub = (
        db.query(FinalSignal.symbol, func.max(FinalSignal.id).label("max_id"))
        .filter(FinalSignal.symbol.in_(symbols))
        .group_by(FinalSignal.symbol)
        .subquery()
    )
    rows = db.query(FinalSignal).join(sub, FinalSignal.id == sub.c.max_id).all()
    return {r.symbol: r for r in rows}


@router.get("/indicators")
def list_indicators():
    return {"indicators": INDICATOR_CATALOG}


@router.get("/sectors")
def list_sectors(db: Session = Depends(get_db)):
    rows = (
        db.query(Stock.sector)
        .filter(Stock.sector.isnot(None), Stock.sector != "")
        .distinct()
        .order_by(Stock.sector.asc())
        .all()
    )
    return {"sectors": [r[0] for r in rows]}


@router.post("/universe/sync")
def trigger_universe_sync(limit: int = Query(0, ge=0), db: Session = Depends(get_db)):
    res = sync_nse_universe(db, limit=limit)
    return res


@router.get("/universe")
def list_nse_stocks(
    q: Optional[str] = None,
    sector: Optional[str] = None,
    min_price: Optional[float] = None,
    max_price: Optional[float] = None,
    min_mcap: Optional[float] = None,
    max_pe: Optional[float] = None,
    only_with_data: bool = False,
    sort_by: str = Query("symbol"),
    sort_dir: str = Query("asc"),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    db: Session = Depends(get_db),
):
    query = db.query(Stock).filter(Stock.is_active.is_(True))
    if q:
        term = f"%{q.strip().upper()}%"
        query = query.filter(or_(func.upper(Stock.symbol).like(term), func.upper(Stock.company_name).like(term)))
    if sector:
        query = query.filter(Stock.sector == sector)

    # Join latest fundamentals if filtering or sorting by numeric fields
    fund_sort_fields = {
        "current_price", "market_cap", "pe_ratio", "pb_ratio", "roe", "eps",
        "dividend_yield", "return_1d", "return_1w", "return_1m", "return_1y", "rsi_14", "volume",
    }
    needs_fund = any(x is not None for x in (min_price, max_price, min_mcap, max_pe)) or only_with_data or (sort_by in fund_sort_fields)

    if needs_fund:
        sub = (
            db.query(FundamentalData.stock_id, func.max(FundamentalData.as_of_date).label("max_dt"))
            .group_by(FundamentalData.stock_id)
            .subquery()
        )
        query = query.outerjoin(sub, Stock.id == sub.c.stock_id).outerjoin(
            FundamentalData,
            (FundamentalData.stock_id == sub.c.stock_id) & (FundamentalData.as_of_date == sub.c.max_dt),
        )
        if only_with_data:
            query = query.filter(FundamentalData.current_price.isnot(None))
        if min_price is not None:
            query = query.filter(FundamentalData.current_price >= min_price)
        if max_price is not None:
            query = query.filter(FundamentalData.current_price <= max_price)
        if min_mcap is not None:
            query = query.filter(FundamentalData.market_cap >= min_mcap)
        if max_pe is not None:
            query = query.filter(FundamentalData.pe_ratio.isnot(None), FundamentalData.pe_ratio <= max_pe)

        if sort_by in fund_sort_fields:
            col = getattr(FundamentalData, sort_by)
            order_fn = desc if sort_dir.lower() == "desc" else asc
            query = query.order_by(col.is_(None).asc(), order_fn(col), Stock.symbol.asc())
        else:
            col = getattr(Stock, sort_by if hasattr(Stock, sort_by) else "symbol")
            query = query.order_by(desc(col) if sort_dir.lower() == "desc" else asc(col))
    else:
        col = getattr(Stock, sort_by if hasattr(Stock, sort_by) else "symbol")
        query = query.order_by(desc(col) if sort_dir.lower() == "desc" else asc(col))

    total = query.count()
    stocks = query.offset((page - 1) * page_size).limit(page_size).all()
    stock_ids = [s.id for s in stocks]
    symbols = [s.symbol for s in stocks]
    fmap = _latest_funds_map(db, stock_ids)
    smap = _latest_signals_map(db, symbols)

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": max(1, (total + page_size - 1) // page_size),
        "items": [_serialize_stock_row(s, fmap.get(s.id), smap.get(s.symbol)) for s in stocks],
    }


@router.get("/discovery")
def stock_discovery(
    min_roe: Optional[float] = None,
    max_pe: Optional[float] = None,
    min_div_yield: Optional[float] = None,
    signal: Optional[str] = None,
    sector: Optional[str] = None,
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    sub = (
        db.query(FundamentalData.stock_id, func.max(FundamentalData.as_of_date).label("max_dt"))
        .group_by(FundamentalData.stock_id)
        .subquery()
    )
    rows = (
        db.query(Stock, FundamentalData)
        .join(sub, Stock.id == sub.c.stock_id)
        .join(FundamentalData, (FundamentalData.stock_id == sub.c.stock_id) & (FundamentalData.as_of_date == sub.c.max_dt))
        .all()
    )
    symbols = [s.symbol for s, _ in rows]
    smap = _latest_signals_map(db, symbols)
    items = []
    for stock, fund in rows:
        sig = smap.get(stock.symbol)
        if sector and stock.sector != sector:
            continue
        if min_roe is not None and (fund.roe is None or fund.roe < min_roe):
            continue
        if max_pe is not None and (fund.pe_ratio is None or fund.pe_ratio > max_pe):
            continue
        if min_div_yield is not None and (fund.dividend_yield is None or fund.dividend_yield < min_div_yield):
            continue
        if signal and (not sig or sig.final_decision.upper() != signal.upper()):
            continue
        items.append(_serialize_stock_row(stock, fund, sig))

    items.sort(key=lambda x: (x["market_cap"] or 0), reverse=True)
    return {"total": len(items), "items": items[:limit]}


@router.get("/search")
def search_stocks(q: str = Query(..., min_length=1), db: Session = Depends(get_db)):
    term = f"%{q.strip().upper()}%"
    matches = (
        db.query(Stock)
        .filter(
            Stock.is_active.is_(True),
            or_(func.upper(Stock.symbol).like(term), func.upper(Stock.company_name).like(term)),
        )
        .order_by(Stock.symbol.asc())
        .limit(20)
        .all()
    )
    fmap = _latest_funds_map(db, [m.id for m in matches])
    result = []
    for m in matches:
        f = fmap.get(m.id)
        result.append(
            {
                "symbol": m.yahoo_symbol,
                "nse_symbol": m.symbol,
                "description": m.company_name,
                "sector": m.sector,
                "exchange": m.exchange,
                "price": f.current_price if f else None,
                "changePercent": f.return_1d if f else None,
                "data_source": f.data_source if f else m.data_source,
            }
        )
    return {"result": result}


@router.get("/quote/{symbol}")
def get_quote(symbol: str, refresh: bool = False):
    quote = market_data_manager.get_quote(symbol, force_refresh=refresh)
    if quote is None:
        raise HTTPException(status_code=404, detail=f"Live quote unavailable for '{symbol}'.")
    return {
        "symbol": quote.symbol,
        "c": quote.current_price,
        "o": quote.day_open,
        "h": quote.day_high,
        "l": quote.day_low,
        "pc": quote.previous_close,
        "v": quote.volume,
        "d": quote.change,
        "dp": quote.change_percent,
        "t": int(quote.fetched_at.timestamp() * 1000),
        "data_source": quote.data_source,
        "fetched_at": quote.fetched_at.isoformat(),
        "isMock": False,
    }


@router.post("/quotes")
def get_batch_quotes(payload: BatchQuotesRequest):
    if not payload.symbols:
        return {}
    quotes = market_data_manager.get_batch_quotes(payload.symbols[:50])
    response = {}
    for sym in payload.symbols[:50]:
        norm = normalize_nse_symbol(sym)
        q = quotes.get(norm)
        if q:
            response[sym] = {
                "symbol": q.symbol,
                "c": q.current_price,
                "o": q.day_open,
                "h": q.day_high,
                "l": q.day_low,
                "pc": q.previous_close,
                "v": q.volume,
                "d": q.change,
                "dp": q.change_percent,
                "t": int(q.fetched_at.timestamp() * 1000),
                "data_source": q.data_source,
                "isMock": False,
            }
    return response


@router.get("/chart/{symbol}")
def get_chart(symbol: str, range: str = Query("6m"), refresh: bool = False, db: Session = Depends(get_db)):
    range_period_map = {"1m": "1mo", "3m": "3mo", "6m": "6mo", "1y": "1y", "2y": "2y", "5y": "5y"}
    period = range_period_map.get(range, "1y")
    stock = get_or_create_stock(db, symbol)
    df = get_history_dataframe(db, stock)
    if df.empty or refresh or len(df) < 10:
        sync_stock_history(db, stock.symbol, period="2y" if period in ("1mo", "3mo", "6mo", "1y", "2y") else "5y", force_refresh=refresh)
        df = get_history_dataframe(db, stock)
    if df.empty:
        raise HTTPException(status_code=404, detail=f"No historical chart data available for '{symbol}'.")

    ind = compute_indicators_df(df)
    slice_map = {"1m": 22, "3m": 66, "6m": 130, "1y": 252, "2y": 504, "5y": 1260}
    tail_n = slice_map.get(range, 130)
    ind = ind.tail(tail_n)

    def _f(v):
        if v is None:
            return None
        try:
            import math
            fv = float(v)
            return None if (math.isnan(fv) or math.isinf(fv)) else round(fv, 2)
        except Exception:
            return None

    data = [
        {
            "date": str(r["trade_date"]),
            "open": _f(r["open"]),
            "high": _f(r["high"]),
            "low": _f(r["low"]),
            "close": _f(r["close"]),
            "volume": _f(r["volume"]),
            "sma_20": _f(r.get("sma_20")),
            "sma_50": _f(r.get("sma_50")),
            "sma_200": _f(r.get("sma_200")),
            "rsi_14": _f(r.get("rsi_14")),
            "macd": _f(r.get("macd")),
            "macd_signal": _f(r.get("macd_signal")),
            "bb_upper": _f(r.get("bb_upper")),
            "bb_lower": _f(r.get("bb_lower")),
        }
        for _, r in ind.iterrows()
    ]
    return {"symbol": stock.symbol, "range": range, "data_source": "market_data_db/yfinance", "data": data, "isMock": False}


@router.get("/details/{symbol}")
def get_stock_details(symbol: str, refresh: bool = False, db: Session = Depends(get_db)):
    stock = get_or_create_stock(db, symbol)
    fund = get_latest_fundamental(db, stock)
    if fund is None or refresh:
        fund = sync_stock_full(db, stock.symbol, period="2y", force_refresh=refresh)
    if fund is None:
        raise HTTPException(status_code=404, detail=f"Unable to load live data for symbol '{stock.symbol}'.")

    sig = (
        db.query(FinalSignal)
        .filter(FinalSignal.symbol == stock.symbol)
        .order_by(FinalSignal.generated_at.desc())
        .first()
    )
    row = _serialize_stock_row(stock, fund, sig)
    row.update(
        {
            "day_open": fund.day_open,
            "day_high": fund.day_high,
            "day_low": fund.day_low,
            "avg_volume": fund.avg_volume,
            "forward_pe": fund.forward_pe,
            "debt_to_equity": fund.debt_to_equity,
            "revenue_growth": fund.revenue_growth,
            "earnings_growth": fund.earnings_growth,
            "profit_margin": fund.profit_margin,
            "beta": fund.beta,
            "week_52_high": fund.week_52_high,
            "week_52_low": fund.week_52_low,
            "macd": fund.macd,
            "macd_signal": fund.macd_signal,
            "sma_20": fund.sma_20,
            "ema_20": fund.ema_20,
            "bb_upper": fund.bb_upper,
            "bb_lower": fund.bb_lower,
            "latest_signal_details": {
                "id": sig.id,
                "final_decision": sig.final_decision,
                "confidence_score": sig.confidence_score,
                "agreement_level": sig.agreement_level,
                "reasons": sig.reasons,
                "warnings": sig.warnings,
                "generated_at": sig.generated_at.isoformat(),
            } if sig else None,
            "fetched_at": fund.fetched_at.isoformat() if fund.fetched_at else datetime.now(timezone.utc).isoformat(),
        }
    )
    return row


@router.get("/compare")
def compare_stocks(symbols: str = Query(..., description="Comma-separated NSE symbols"), db: Session = Depends(get_db)):
    sym_list = [normalize_nse_symbol(s) for s in symbols.split(",") if s.strip()][:5]
    if not sym_list:
        raise HTTPException(status_code=400, detail="Provide at least one symbol.")
    results = []
    for sym in sym_list:
        stock = get_or_create_stock(db, sym)
        fund = get_latest_fundamental(db, stock)
        if fund is None:
            fund = sync_stock_full(db, sym, period="1y")
        sig = (
            db.query(FinalSignal)
            .filter(FinalSignal.symbol == sym)
            .order_by(FinalSignal.generated_at.desc())
            .first()
        )
        results.append(_serialize_stock_row(stock, fund, sig))
    return {"stocks": results}


@router.post("/seed-popular")
def seed_popular_fundamentals(limit: int = Query(15, ge=1, le=50), db: Session = Depends(get_db)):
    """Fetch real live fundamentals & 2Y history for top liquid NSE equities into PostgreSQL/SQLite."""
    popular = [
        "RELIANCE", "TCS", "HDFCBANK", "ICICIBANK", "INFY", "BHARTIARTL", "SBIN",
        "ITC", "LT", "HINDUNILVR", "KOTAKBANK", "AXISBANK", "WIPRO", "HCLTECH",
        "MARUTI", "SUNPHARMA", "TITAN", "BAJFINANCE", "ASIANPAINT", "NTPC",
        "POWERGRID", "TATASTEEL", "JSWSTEEL", "ONGC", "TECHM", "DRREDDY", "CIPLA",
        "COALINDIA", "POLYCAB", "ADANIPORTS",
    ][:limit]
    synced = []
    failed = []
    for sym in popular:
        try:
            rec = sync_stock_full(db, sym, period="2y")
            if rec:
                synced.append(sym)
            else:
                failed.append(sym)
        except Exception:
            failed.append(sym)
    return {"synced_count": len(synced), "synced": synced, "failed": failed}
