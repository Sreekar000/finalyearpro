import csv
import io
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional
import requests

from app.config import BASE_DIR

logger = logging.getLogger(__name__)

NSE_EQUITY_CSV_URLS = [
    "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv",
    "https://archives.nseindia.com/content/equities/EQUITY_L.csv",
]

CACHE_FILE = BASE_DIR / "artifacts" / "nse_equity_list_cache.csv"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept": "text/csv,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.nseindia.com/",
}


def _parse_listing_date(raw: Optional[str]) -> Optional[datetime.date]:
    if not raw:
        return None
    raw = raw.strip()
    for fmt in ("%d-%b-%Y", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    return None


def parse_nse_equity_csv(csv_text: str) -> List[Dict]:
    """Parse official NSE EQUITY_L.csv into normalized stock dicts."""
    reader = csv.DictReader(io.StringIO(csv_text))
    stocks: List[Dict] = []
    seen = set()
    for row in reader:
        cleaned = {(k.strip().upper() if k else ""): (v.strip() if isinstance(v, str) else v) for k, v in row.items()}
        symbol = (cleaned.get("SYMBOL") or "").upper()
        series = (cleaned.get("SERIES") or "EQ").upper()
        if not symbol or series not in ("EQ", "BE", "BZ", "SM", "ST"):
            continue
        # Prioritize EQ series; skip duplicate symbol rows
        if symbol in seen:
            continue
        seen.add(symbol)
        company_name = cleaned.get("NAME OF COMPANY") or symbol
        isin = cleaned.get("ISIN NUMBER") or None
        listing_date = _parse_listing_date(cleaned.get("DATE OF LISTING"))
        stocks.append(
            {
                "symbol": symbol,
                "yahoo_symbol": f"{symbol}.NS",
                "company_name": company_name,
                "isin": isin,
                "exchange": "NSE",
                "series": series,
                "listing_date": listing_date,
                "data_source": "NSE_EQUITY_L_CSV",
            }
        )
    return stocks


def fetch_nse_equity_universe() -> tuple[List[Dict], str]:
    """
    Dynamically fetch all NSE-listed equity securities from official NSE archives.
    Saves a local cache of the real CSV so offline restarts remain accurate without fabrication.
    Returns (stocks_list, source_label).
    """
    session = requests.Session()
    session.headers.update(HEADERS)

    # Try priming NSE cookies briefly (ignore failures)
    try:
        session.get("https://www.nseindia.com", timeout=6)
    except Exception:
        pass

    for url in NSE_EQUITY_CSV_URLS:
        try:
            resp = session.get(url, timeout=20)
            if resp.status_code == 200 and "SYMBOL" in resp.text[:300].upper():
                stocks = parse_nse_equity_csv(resp.text)
                if len(stocks) > 100:
                    CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
                    CACHE_FILE.write_text(resp.text, encoding="utf-8")
                    logger.info("Fetched %d NSE equities live from %s", len(stocks), url)
                    return stocks, "NSE_EQUITY_L_CSV_LIVE"
        except Exception as exc:
            logger.warning("Failed fetching NSE universe from %s: %s", url, exc)

    # Fallback to previously downloaded real NSE CSV cache (never fabricated)
    if CACHE_FILE.exists():
        text = CACHE_FILE.read_text(encoding="utf-8")
        stocks = parse_nse_equity_csv(text)
        if stocks:
            logger.info("Loaded %d NSE equities from cached official CSV", len(stocks))
            return stocks, "NSE_EQUITY_L_CSV_CACHE"

    logger.error("Unable to fetch NSE equity universe from live URLs or local cache.")
    return [], "UNAVAILABLE"
