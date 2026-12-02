"""Price alert evaluation. Called on demand and by the Celery beat schedule (app/worker.py)."""
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.timeutil import ensure_utc, now
from app.models import PriceAlert, User
from app.search.service import quick_prices
from app.services.notify import notify
from app.suppliers.base import SearchQuery

RENOTIFY_AFTER = timedelta(hours=12)


async def check_alert(db: Session, alert: PriceAlert) -> dict:
    dep = date.fromisoformat(alert.departure_date)
    if dep < now().date():
        alert.active = False
        db.commit()
        return {"alert_id": alert.id, "status": "expired"}
    lowest, count, outcomes = await quick_prices(db, SearchQuery(alert.origin, alert.destination, dep, alert.adults, 0, 0, alert.cabin))
    alert.last_checked_at = now()
    status = "no_offers"
    if lowest is not None:
        alert.last_price = lowest
        status = "above_target"
        simulated = all(o.is_simulated for o in outcomes if o.offers)
        if lowest <= alert.target_price:
            status = "below_target"
            recent = alert.triggered_at and now() - ensure_utc(alert.triggered_at) < RENOTIFY_AFTER
            if not recent:
                alert.triggered_at = now()
                user = db.get(User, alert.user_id)
                body = (f"{alert.origin} to {alert.destination} on {alert.departure_date}: the lowest total we can see is "
                        f"₹{lowest / 100:,.0f}, at or below your target of ₹{alert.target_price / 100:,.0f}. Prices can change at any time."
                        + (" (Simulated data.)" if simulated else ""))
                if alert.notify_email and user:
                    notify(db, user_id=user.id, to=user.email, kind="price_alert", subject=f"Fare alert: {alert.origin} to {alert.destination}", body=body)
                if alert.notify_sms and user and user.phone:
                    notify(db, user_id=user.id, to=user.phone, kind="price_alert", subject="Fare alert", body=body, channel="sms")
                if alert.notify_whatsapp and user and user.whatsapp_number and user.whatsapp_verified_at:
                    notify(db, user_id=user.id, to=user.whatsapp_number, kind="price_alert", subject="Fare alert", body=body, channel="whatsapp",
                           template=get_settings().whatsapp_alert_template,
                           params=[f"{alert.origin} to {alert.destination}", alert.departure_date, f"₹{lowest / 100:,.0f}", f"₹{alert.target_price / 100:,.0f}"])
                notify(db, user_id=alert.user_id, to=None, kind="price_alert", subject=f"Fare alert: {alert.origin} to {alert.destination}",
                       body=body, channel="inapp")
    db.commit()
    return {"alert_id": alert.id, "status": status, "lowest_price": lowest, "target_price": alert.target_price, "offers_seen": count}


async def check_all_alerts(db: Session) -> list[dict]:
    alerts = db.scalars(select(PriceAlert).where(PriceAlert.active.is_(True))).all()
    return [await check_alert(db, a) for a in alerts]
