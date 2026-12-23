import logging
import smtplib
from datetime import datetime
from email.message import EmailMessage
from typing import Set
import pytz
from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal
from app.models import AlertRule, FinalSignal, Notification, Stock, User
from app.services.decision_engine import generate_decision
from app.services.market_sync import build_feature_dict, log_system_event, sync_stock_full

logger = logging.getLogger(__name__)

# Official recurring NSE market holidays (fixed dates + representative annual list; extend via env/config)
NSE_FIXED_HOLIDAYS: Set[str] = {
    "01-26",  # Republic Day
    "05-01",  # Maharashtra Day
    "08-15",  # Independence Day
    "10-02",  # Gandhi Jayanti
    "12-25",  # Christmas
}

_scheduler: BackgroundScheduler | None = None


def is_nse_market_open(now_utc: datetime | None = None) -> tuple[bool, str]:
    tz = pytz.timezone(settings.MARKET_TIMEZONE)
    now_ist = (now_utc or datetime.now(pytz.utc)).astimezone(tz)
    if now_ist.weekday() >= 5:
        return False, "Weekend (Market Closed)"
    if now_ist.strftime("%m-%d") in NSE_FIXED_HOLIDAYS:
        return False, "NSE Holiday (Market Closed)"
    minutes = now_ist.hour * 60 + now_ist.minute
    # 09:15 IST (555) to 15:30 IST (930)
    if 555 <= minutes <= 930:
        return True, f"Market Open ({now_ist.strftime('%H:%M IST')})"
    return False, f"Outside Trading Hours ({now_ist.strftime('%H:%M IST')})"


def send_email_notification(to_email: str, subject: str, body: str) -> bool:
    if not (settings.SMTP_ENABLED and settings.SMTP_HOST and settings.SMTP_FROM):
        return False
    try:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = settings.SMTP_FROM
        msg["To"] = to_email
        msg.set_content(body)
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as server:
            server.starttls()
            if settings.SMTP_USER and settings.SMTP_PASSWORD:
                server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            server.send_message(msg)
        return True
    except Exception as exc:
        logger.warning("SMTP email failed to %s: %s", to_email, exc)
        return False


def _compare_val(actual: float, op: str, target: float) -> bool:
    if op == ">":
        return actual > target
    if op == "<":
        return actual < target
    if op == ">=":
        return actual >= target
    if op == "<=":
        return actual <= target
    if op == "==":
        return abs(actual - target) < 1e-6
    return False


def evaluate_alerts_for_symbol(db: Session, symbol: str, latest_price: float | None = None, latest_signal: str | None = None, features: dict | None = None) -> int:
    rules = db.query(AlertRule).filter(AlertRule.symbol == symbol, AlertRule.is_active.is_(True)).all()
    triggered = 0
    for rule in rules:
        fire = False
        msg = ""
        if rule.alert_type == "price" and latest_price is not None and rule.condition_operator and rule.threshold_value is not None:
            if _compare_val(latest_price, rule.condition_operator, rule.threshold_value):
                fire = True
                msg = f"{symbol} price ₹{latest_price:.2f} triggered condition {rule.condition_operator} ₹{rule.threshold_value:.2f}."
        elif rule.alert_type == "signal" and latest_signal and rule.target_signal:
            if latest_signal.upper() == rule.target_signal.upper():
                fire = True
                msg = f"{symbol} generated target signal {latest_signal}."
        elif rule.alert_type == "indicator" and features and rule.indicator and rule.condition_operator and rule.threshold_value is not None:
            val = features.get(rule.indicator)
            if val is not None and _compare_val(float(val), rule.condition_operator, rule.threshold_value):
                fire = True
                msg = f"{symbol} {rule.indicator}={val:.2f} triggered {rule.condition_operator} {rule.threshold_value}."

        if fire:
            # Avoid duplicate spam within 60 minutes
            now = datetime.now(pytz.utc)
            if rule.last_triggered_at:
                last_t = rule.last_triggered_at if rule.last_triggered_at.tzinfo else rule.last_triggered_at.replace(tzinfo=pytz.utc)
                if (now - last_t).total_seconds() < 3600:
                    continue
            rule.last_triggered_at = now
            notif = Notification(
                user_id=rule.user_id,
                title=f"Alert Triggered: {symbol}",
                message=msg,
                notification_type=rule.alert_type,
                symbol=symbol,
                is_read=False,
                metadata_json={"alert_rule_id": rule.id},
            )
            db.add(notif)
            user = db.query(User).filter(User.id == rule.user_id).first()
            if user and user.email_notifications:
                send_email_notification(user.email, f"[Stock DSS] Alert: {symbol}", msg)
            triggered += 1
    if triggered:
        db.commit()
    return triggered


def run_scheduled_scan(force: bool = False):
    market_open, status_msg = is_nse_market_open()
    if settings.RESPECT_MARKET_HOURS and not market_open and not force:
        logger.info("Skipping scheduled scan: %s", status_msg)
        return

    db = SessionLocal()
    try:
        # Scan active alert symbols + recently updated stocks (limit batch size for API friendliness)
        alert_syms = {r.symbol for r in db.query(AlertRule).filter(AlertRule.is_active.is_(True)).all()}
        recent_stocks = (
            db.query(Stock)
            .filter(Stock.is_active.is_(True))
            .order_by(Stock.last_updated.desc())
            .limit(10)
            .all()
        )
        symbols = list(alert_syms.union({s.symbol for s in recent_stocks}))[:15]
        if not symbols:
            return

        users = db.query(User).filter(User.is_active.is_(True), User.scan_enabled.is_(True)).all()
        primary_user = users[0] if users else None

        scanned = 0
        alerts_fired = 0
        for sym in symbols:
            try:
                fund = sync_stock_full(db, sym, period="1y")
                decision = generate_decision(db, sym, user=primary_user, include_ml=True, persist=True)
                stock = db.query(Stock).filter(Stock.symbol == sym).first()
                features, _, _ = build_feature_dict(db, stock, refresh_if_missing=False) if stock else ({}, None, None)
                alerts_fired += evaluate_alerts_for_symbol(
                    db,
                    sym,
                    latest_price=fund.current_price if fund else None,
                    latest_signal=decision["final_decision"],
                    features=features,
                )
                scanned += 1
            except Exception as exc:
                logger.warning("Scheduled scan failed for %s: %s", sym, exc)

        log_system_event(
            db,
            "scheduler",
            "scheduled_scan_complete",
            f"Scanned {scanned}/{len(symbols)} stocks, triggered {alerts_fired} alerts ({status_msg}).",
            details={"scanned": scanned, "alerts_triggered": alerts_fired, "market_status": status_msg},
        )
    finally:
        db.close()


def start_scheduler():
    global _scheduler
    if not settings.SCHEDULER_ENABLED or _scheduler is not None:
        return
    _scheduler = BackgroundScheduler(timezone=settings.MARKET_TIMEZONE)
    _scheduler.add_job(
        run_scheduled_scan,
        trigger="interval",
        minutes=max(5, settings.SCAN_INTERVAL_MINUTES),
        id="nse_market_scan",
        replace_existing=True,
        max_instances=1,
    )
    _scheduler.start()
    logger.info("Background scheduler started (interval=%d min).", settings.SCAN_INTERVAL_MINUTES)


def stop_scheduler():
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
