from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AlertRule, Notification, SystemLog, User, Watchlist, WatchlistItem
from app.providers.base import normalize_nse_symbol
from app.schemas import (
    AlertCreateRequest,
    AlertUpdateRequest,
    WatchlistCreateRequest,
    WatchlistItemAddRequest,
)
from app.security import get_current_user
from app.services.scheduler import run_scheduled_scan

router = APIRouter(tags=["Alerts, Notifications, Watchlists & Logs"])


# ---------- Watchlists (backward compatible with existing React WatchlistContext) ----------
def _serialize_wl(wl: Watchlist) -> dict:
    return {
        "id": wl.id,
        "userId": wl.user_id,
        "name": wl.name,
        "WatchlistItems": [
            {
                "id": item.id,
                "watchlistId": item.watchlist_id,
                "stockSymbol": item.stock_symbol,
                "companyName": item.company_name,
            }
            for item in wl.items
        ],
    }


@router.get("/api/watchlists")
def list_watchlists(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(Watchlist).filter(Watchlist.user_id == current_user.id).order_by(Watchlist.id.asc()).all()
    return [_serialize_wl(w) for w in rows]


@router.post("/api/watchlists", status_code=status.HTTP_201_CREATED)
def create_watchlist(
    payload: WatchlistCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    wl = Watchlist(user_id=current_user.id, name=payload.name.strip())
    db.add(wl)
    db.commit()
    db.refresh(wl)
    return _serialize_wl(wl)


@router.put("/api/watchlists/{wl_id}")
def rename_watchlist(
    wl_id: int,
    payload: WatchlistCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    wl = db.query(Watchlist).filter(Watchlist.id == wl_id, Watchlist.user_id == current_user.id).first()
    if not wl:
        raise HTTPException(status_code=404, detail="Watchlist not found.")
    wl.name = payload.name.strip()
    db.commit()
    return _serialize_wl(wl)


@router.delete("/api/watchlists/{wl_id}")
def delete_watchlist(
    wl_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    wl = db.query(Watchlist).filter(Watchlist.id == wl_id, Watchlist.user_id == current_user.id).first()
    if not wl:
        raise HTTPException(status_code=404, detail="Watchlist not found.")
    db.delete(wl)
    db.commit()
    return {"deleted": True}


@router.post("/api/watchlists/{wl_id}/items", status_code=status.HTTP_201_CREATED)
def add_watchlist_item(
    wl_id: int,
    payload: WatchlistItemAddRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    wl = db.query(Watchlist).filter(Watchlist.id == wl_id, Watchlist.user_id == current_user.id).first()
    if not wl:
        raise HTTPException(status_code=404, detail="Watchlist not found.")
    sym = payload.stockSymbol.upper()
    if not sym.endswith(".NS") and not sym.startswith("^"):
        sym = f"{sym}.NS"
    exists = (
        db.query(WatchlistItem)
        .filter(WatchlistItem.watchlist_id == wl.id, WatchlistItem.stock_symbol == sym)
        .first()
    )
    if exists:
        raise HTTPException(status_code=400, detail="Symbol already in watchlist.")
    item = WatchlistItem(watchlist_id=wl.id, stock_symbol=sym, company_name=payload.companyName or sym)
    db.add(item)
    db.commit()
    db.refresh(item)
    return {
        "id": item.id,
        "watchlistId": item.watchlist_id,
        "stockSymbol": item.stock_symbol,
        "companyName": item.company_name,
    }


@router.delete("/api/watchlists/{wl_id}/items/{item_id}")
def delete_watchlist_item(
    wl_id: int,
    item_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    wl = db.query(Watchlist).filter(Watchlist.id == wl_id, Watchlist.user_id == current_user.id).first()
    if not wl:
        raise HTTPException(status_code=404, detail="Watchlist not found.")
    item = db.query(WatchlistItem).filter(WatchlistItem.id == item_id, WatchlistItem.watchlist_id == wl.id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Watchlist item not found.")
    db.delete(item)
    db.commit()
    return {"deleted": True}


# ---------- Alerts ----------
@router.get("/api/alerts")
def list_alerts(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(AlertRule).filter(AlertRule.user_id == current_user.id).order_by(AlertRule.created_at.desc()).all()
    return {
        "alerts": [
            {
                "id": r.id,
                "symbol": r.symbol,
                "alert_type": r.alert_type,
                "condition_operator": r.condition_operator,
                "threshold_value": r.threshold_value,
                "target_signal": r.target_signal,
                "indicator": r.indicator,
                "is_active": r.is_active,
                "last_triggered_at": r.last_triggered_at.isoformat() if r.last_triggered_at else None,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]
    }


@router.post("/api/alerts", status_code=status.HTTP_201_CREATED)
def create_alert(
    payload: AlertCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rule = AlertRule(
        user_id=current_user.id,
        symbol=normalize_nse_symbol(payload.symbol),
        alert_type=payload.alert_type,
        condition_operator=payload.condition_operator,
        threshold_value=payload.threshold_value,
        target_signal=payload.target_signal,
        indicator=payload.indicator,
        is_active=payload.is_active,
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return {
        "id": rule.id,
        "symbol": rule.symbol,
        "alert_type": rule.alert_type,
        "condition_operator": rule.condition_operator,
        "threshold_value": rule.threshold_value,
        "target_signal": rule.target_signal,
        "indicator": rule.indicator,
        "is_active": rule.is_active,
    }


@router.put("/api/alerts/{alert_id}")
def update_alert(
    alert_id: int,
    payload: AlertUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rule = db.query(AlertRule).filter(AlertRule.id == alert_id, AlertRule.user_id == current_user.id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="Alert rule not found.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(rule, k, v)
    db.commit()
    return {"updated": True, "id": rule.id, "is_active": rule.is_active}


@router.delete("/api/alerts/{alert_id}")
def delete_alert(
    alert_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rule = db.query(AlertRule).filter(AlertRule.id == alert_id, AlertRule.user_id == current_user.id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="Alert rule not found.")
    db.delete(rule)
    db.commit()
    return {"deleted": True, "id": alert_id}


# ---------- Notifications ----------
@router.get("/api/notifications")
def list_notifications(
    unread_only: bool = False,
    limit: int = Query(50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Notification).filter(Notification.user_id == current_user.id)
    if unread_only:
        q = q.filter(Notification.is_read.is_(False))
    rows = q.order_by(Notification.created_at.desc()).limit(limit).all()
    unread_count = db.query(Notification).filter(Notification.user_id == current_user.id, Notification.is_read.is_(False)).count()
    return {
        "unread_count": unread_count,
        "notifications": [
            {
                "id": n.id,
                "title": n.title,
                "message": n.message,
                "notification_type": n.notification_type,
                "symbol": n.symbol,
                "is_read": n.is_read,
                "created_at": n.created_at.isoformat() if n.created_at else None,
            }
            for n in rows
        ],
    }


@router.post("/api/notifications/{notif_id}/read")
def mark_notification_read(
    notif_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    n = db.query(Notification).filter(Notification.id == notif_id, Notification.user_id == current_user.id).first()
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found.")
    n.is_read = True
    db.commit()
    return {"updated": True}


@router.post("/api/notifications/read-all")
def mark_all_notifications_read(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.query(Notification).filter(Notification.user_id == current_user.id, Notification.is_read.is_(False)).update(
        {Notification.is_read: True}
    )
    db.commit()
    return {"updated": True}


# ---------- System Logs & Manual Scan ----------
@router.get("/api/system/logs")
def list_system_logs(limit: int = Query(50, ge=1, le=200), db: Session = Depends(get_db)):
    rows = db.query(SystemLog).order_by(SystemLog.created_at.desc()).limit(limit).all()
    return {
        "logs": [
            {
                "id": r.id,
                "level": r.level,
                "module": r.module,
                "event": r.event,
                "message": r.message,
                "details": r.details_json,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]
    }


@router.post("/api/system/scan-now")
def trigger_manual_scan(current_user: User = Depends(get_current_user)):
    run_scheduled_scan(force=True)
    return {"status": "completed"}
