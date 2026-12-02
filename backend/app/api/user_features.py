from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import reference as ref
from app.api.auth import tier
from app.core.db import get_db
from app.core.cache import cache_get, cache_set
from app.core.config import get_settings
from app.core.security import current_user, random_otp, random_token, rate_limit
from app.core.timeutil import now
from app.models import (
    Banner, Booking, Coupon, GroupMember, GroupTrip, Journey, Notification, PriceAlert, SavedSearch, User,
)
from app.notifications import check_alert, check_all_alerts
from app.services.notify import audit, notify

router = APIRouter(prefix="/me", tags=["user"])
groups_router = APIRouter(prefix="/groups", tags=["groups"])


class AlertIn(BaseModel):
    origin: str = Field(min_length=3, max_length=3)
    destination: str = Field(min_length=3, max_length=3)
    departure_date: date
    adults: int = Field(1, ge=1, le=9)
    cabin: str = "economy"
    target_price: int = Field(gt=0, description="Target total in minor units")
    notify_email: bool = True
    notify_sms: bool = False
    notify_whatsapp: bool = False


def alert_out(a: PriceAlert) -> dict:
    return {"id": a.id, "origin": a.origin, "destination": a.destination, "departure_date": a.departure_date, "adults": a.adults,
            "cabin": a.cabin, "target_price": a.target_price, "last_price": a.last_price, "active": a.active,
            "notify_email": a.notify_email, "notify_sms": a.notify_sms, "notify_whatsapp": a.notify_whatsapp,
            "last_checked_at": a.last_checked_at.isoformat() if a.last_checked_at else None,
            "triggered_at": a.triggered_at.isoformat() if a.triggered_at else None,
            "status": "no_data" if a.last_price is None else "below_target" if a.last_price <= a.target_price else "above_target"}


@router.get("/alerts")
def list_alerts(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [alert_out(a) for a in db.scalars(select(PriceAlert).where(PriceAlert.user_id == user.id).order_by(PriceAlert.id.desc()))]


@router.post("/alerts")
async def create_alert(p: AlertIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    o, d = p.origin.upper(), p.destination.upper()
    if o not in ref.airports() or not ref.resolve_city_codes(d) or o == d:
        raise HTTPException(400, "Choose two different, valid airports")
    if p.departure_date < now().date():
        raise HTTPException(400, "The travel date is in the past")
    if db.scalar(select(func.count(PriceAlert.id)).where(PriceAlert.user_id == user.id, PriceAlert.active.is_(True))) >= 20:
        raise HTTPException(400, "You can have up to 20 active alerts")
    dest = ref.resolve_city_codes(d)[0]
    a = PriceAlert(user_id=user.id, origin=o, destination=dest, departure_date=p.departure_date.isoformat(), adults=p.adults, cabin=p.cabin,
                   target_price=p.target_price, notify_email=p.notify_email, notify_sms=p.notify_sms,
                   notify_whatsapp=p.notify_whatsapp and bool(user.whatsapp_verified_at))
    db.add(a)
    db.commit()
    await check_alert(db, a)  # evaluate immediately so the user sees the current price
    return alert_out(a)


@router.post("/alerts/check")
async def check_alerts(user: User = Depends(current_user), db: Session = Depends(get_db)):
    alerts = db.scalars(select(PriceAlert).where(PriceAlert.user_id == user.id, PriceAlert.active.is_(True))).all()
    return [await check_alert(db, a) for a in alerts]


@router.delete("/alerts/{alert_id}")
def delete_alert(alert_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = db.get(PriceAlert, alert_id)
    if not a or a.user_id != user.id:
        raise HTTPException(404, "Alert not found")
    db.delete(a)
    db.commit()
    return {"deleted": True}


class SavedSearchIn(BaseModel):
    params: dict


@router.get("/saved-searches")
def saved_searches(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(SavedSearch).where(SavedSearch.user_id == user.id).order_by(SavedSearch.id.desc()).limit(30)).all()
    return [{"id": r.id, "params": r.params, "created_at": r.created_at.isoformat()} for r in rows]


@router.post("/saved-searches")
def save_search(p: SavedSearchIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    allowed = {"origin", "destination", "departure_date", "return_date", "adults", "children", "infants", "cabin", "trip_type"}
    row = SavedSearch(user_id=user.id, params={k: v for k, v in p.params.items() if k in allowed})
    db.add(row)
    db.commit()
    return {"id": row.id, "params": row.params}


@router.delete("/saved-searches/{sid}")
def delete_saved_search(sid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r = db.get(SavedSearch, sid)
    if not r or r.user_id != user.id:
        raise HTTPException(404, "Not found")
    db.delete(r)
    db.commit()
    return {"deleted": True}


@router.get("/notifications")
def notifications(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Notification).where(Notification.user_id == user.id).order_by(Notification.id.desc()).limit(50)).all()
    return [{"id": n.id, "channel": n.channel, "kind": n.kind, "subject": n.subject, "body": n.body, "status": n.status,
             "created_at": n.created_at.isoformat()} for n in rows]


@router.get("/dashboard")
def dashboard(user: User = Depends(current_user), db: Session = Depends(get_db)):
    bookings = db.scalars(select(Booking).where(Booking.user_id == user.id, Booking.status.in_(("ticketed", "confirmed", "pending")))
                          .order_by(Booking.id.desc())).all()
    upcoming = []
    for b in bookings:
        j = db.get(Journey, b.items[0].journey_id)
        upcoming.append({"reference": b.reference, "status": b.status, "origin": j.origin, "destination": j.destination,
                         "departure_utc": j.departure_utc.isoformat(), "total": b.grand_total, "is_simulated": b.is_simulated})
    upcoming.sort(key=lambda x: x["departure_utc"])
    alerts = db.scalars(select(PriceAlert).where(PriceAlert.user_id == user.id, PriceAlert.active.is_(True))).all()
    saved = db.scalars(select(SavedSearch).where(SavedSearch.user_id == user.id).order_by(SavedSearch.id.desc()).limit(5)).all()
    coupons = db.scalars(select(Coupon).where(Coupon.active.is_(True))).all()
    eligible = [c for c in coupons if (not c.student_only or user.is_student)]
    return {
        "user": {"name": user.name, "tier": tier(user.loyalty_points), "points": user.loyalty_points},
        "upcoming_trips": upcoming[:5], "alerts": [alert_out(a) for a in alerts],
        "saved_searches": [{"id": s.id, "params": s.params} for s in saved],
        "offers": [{"code": c.code, "description": c.description} for c in eligible],
        "banners": [{"title": b.title, "body": b.body, "link": b.link} for b in db.scalars(select(Banner).where(Banner.active.is_(True))).all()],
    }


# ---- group trips ----
class GroupIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    origin: str | None = None
    destination: str | None = None
    target_date: str | None = None


class MemberIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: str | None = None
    preferences: dict = {}


def group_out(db: Session, g: GroupTrip) -> dict:
    members = db.scalars(select(GroupMember).where(GroupMember.group_id == g.id)).all()
    return {"id": g.id, "name": g.name, "origin": g.origin, "destination": g.destination, "target_date": g.target_date,
            "share_code": g.share_code, "members": [{"id": m.id, "name": m.name, "email": m.email, "preferences": m.preferences,
                                                   "details_complete": m.details_complete} for m in members],
            "summary": {"members": len(members), "complete": sum(m.details_complete for m in members),
                        "cabins": sorted({m.preferences.get("cabin", "economy") for m in members})}}


@groups_router.post("")
def create_group(p: GroupIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    g = GroupTrip(owner_id=user.id, name=p.name, origin=p.origin, destination=p.destination, target_date=p.target_date,
                  share_code=random_token(6)[:8].upper())
    db.add(g)
    db.flush()
    db.add(GroupMember(group_id=g.id, user_id=user.id, name=user.name, email=user.email, preferences=user.preferences or {}, details_complete=True))
    db.commit()
    return group_out(db, g)


@groups_router.get("")
def my_groups(user: User = Depends(current_user), db: Session = Depends(get_db)):
    ids = {m.group_id for m in db.scalars(select(GroupMember).where(GroupMember.user_id == user.id))}
    return [group_out(db, g) for g in db.scalars(select(GroupTrip).where(GroupTrip.id.in_(ids)))] if ids else []


@groups_router.post("/join/{share_code}")
def join_group(share_code: str, p: MemberIn, request: Request, db: Session = Depends(get_db)):
    rate_limit(request, 20, "group")
    g = db.scalar(select(GroupTrip).where(GroupTrip.share_code == share_code.upper()))
    if not g:
        raise HTTPException(404, "Group not found")
    db.add(GroupMember(group_id=g.id, name=p.name, email=p.email, preferences=p.preferences, details_complete=bool(p.preferences)))
    db.commit()
    return group_out(db, g)


_ = (check_all_alerts,)


# ---- WhatsApp opt-in (consent + number verified by a code sent to that number) ----
class WhatsAppIn(BaseModel):
    number: str = Field(pattern=r"^\+\d{10,14}$", description="International format, e.g. +919876543210")
    consent: bool


class WhatsAppVerifyIn(BaseModel):
    code: str = Field(pattern=r"^\d{6}$")


@router.get("/whatsapp")
def whatsapp_status(user: User = Depends(current_user)):
    s = get_settings()
    return {"connected": bool(user.whatsapp_verified_at), "number_last4": (user.whatsapp_number or "")[-4:] or None,
            "available": bool(s.whatsapp_token and s.whatsapp_phone_number_id)}


@router.post("/whatsapp")
def whatsapp_start(p: WhatsAppIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    rate_limit(request, 5, "wa")
    if not p.consent:
        raise HTTPException(400, "Please agree to receive WhatsApp price alerts")
    code = random_otp()
    cache_set(f"wa:{user.id}", {"number": p.number, "code": code}, 600)
    n = notify(db, user_id=user.id, to=p.number, kind="whatsapp_code", subject="WhatsApp verification", body="Your FareFair code", channel="whatsapp",
               template=get_settings().whatsapp_code_template, params=[code])
    db.commit()
    s = get_settings()
    out = {"sent": n.status == "sent", "status": n.status}
    if n.status != "sent" and s.dev_return_otp and s.environment != "production":
        out["dev_code"] = code  # development only: no WhatsApp provider is connected
    elif n.status != "sent":
        raise HTTPException(503, "WhatsApp alerts are not available right now")
    return out


@router.post("/whatsapp/verify")
def whatsapp_verify(p: WhatsAppVerifyIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    rate_limit(request, 10, "wa-verify")
    pending = cache_get(f"wa:{user.id}")
    if not pending or pending["code"] != p.code:
        raise HTTPException(400, "That code is wrong or expired")
    user.whatsapp_number, user.whatsapp_verified_at = pending["number"], now()
    cache_set(f"wa:{user.id}", None, 1)
    audit(db, user, "whatsapp.opt_in", "user", user.id)
    db.commit()
    return {"connected": True, "number_last4": user.whatsapp_number[-4:]}


@router.delete("/whatsapp")
def whatsapp_stop(user: User = Depends(current_user), db: Session = Depends(get_db)):
    user.whatsapp_number, user.whatsapp_verified_at = None, None
    for a in db.scalars(select(PriceAlert).where(PriceAlert.user_id == user.id)):
        a.notify_whatsapp = False
    audit(db, user, "whatsapp.opt_out", "user", user.id)
    db.commit()
    return {"connected": False}
