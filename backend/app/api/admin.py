"""Admin console API. RBAC: admin sees everything; support sees bookings, tickets and users read-only.
Every change is written to the audit log."""
import csv
import io
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import encrypt_secret, require_roles
from app.models import (
    Airline, Airport, AuditLog, Banner, Booking, Coupon, Payment, Refund, SearchRequest, Supplier, SupplierApiLog, SupportTicket, User,
)
from app.ranking.trust import trust_score, trust_state
from app.services.notify import audit

router = APIRouter(prefix="/admin", tags=["admin"])
staff = require_roles("admin", "support")
admin_only = require_roles("admin")


@router.get("/stats")
def stats(db: Session = Depends(get_db), _=Depends(staff)):
    def count(model, *where):
        return db.scalar(select(func.count()).select_from(model).where(*where)) or 0

    revenue = db.scalar(select(func.coalesce(func.sum(Booking.grand_total), 0)).where(Booking.payment_status == "succeeded")) or 0
    by_status = dict(db.execute(select(Booking.status, func.count()).group_by(Booking.status)).all())
    top_routes = db.execute(select(SearchRequest.origin, SearchRequest.destination, func.count().label("n")).group_by(SearchRequest.origin, SearchRequest.destination)
                            .order_by(func.count().desc()).limit(5)).all()
    return {"users": count(User), "searches": count(SearchRequest), "bookings": count(Booking), "bookings_by_status": by_status,
            "paid_volume": revenue, "open_tickets": count(SupportTicket, SupportTicket.status.in_(("open", "in_progress", "escalated"))),
            "pending_refunds": count(Refund, Refund.status.in_(("requested", "processing"))),
            "top_routes": [{"route": f"{r[0]}-{r[1]}", "searches": r[2]} for r in top_routes],
            "note": "paid_volume is the total of paid bookings (including simulated ones) in minor units. FareFair charges no platform fee."}


@router.get("/bookings")
def bookings(status: str | None = None, db: Session = Depends(get_db), _=Depends(staff)):
    q = select(Booking).order_by(Booking.id.desc()).limit(200)
    if status:
        q = q.where(Booking.status == status)
    return [{"reference": b.reference, "status": b.status, "payment_status": b.payment_status, "total": b.grand_total, "email": b.contact_email,
             "is_simulated": b.is_simulated, "created_at": b.created_at.isoformat()} for b in db.scalars(q)]


@router.get("/payments")
def payments(db: Session = Depends(get_db), _=Depends(staff)):
    return [{"id": p.id, "booking_id": p.booking_id, "method": p.method, "status": p.status, "amount": p.amount, "provider": p.provider,
             "failure_reason": p.failure_reason, "created_at": p.created_at.isoformat()}
            for p in db.scalars(select(Payment).order_by(Payment.id.desc()).limit(200))]


@router.get("/refunds")
def refunds(db: Session = Depends(get_db), _=Depends(staff)):
    return [{"id": r.id, "booking_id": r.booking_id, "amount": r.amount, "cancellation_fee": r.cancellation_fee, "status": r.status,
             "created_at": r.created_at.isoformat()} for r in db.scalars(select(Refund).order_by(Refund.id.desc()).limit(200))]


@router.get("/users")
def users(db: Session = Depends(get_db), _=Depends(staff)):
    return [{"id": u.id, "email": u.email, "name": u.name, "role": u.role, "active": u.is_active, "points": u.loyalty_points,
             "created_at": u.created_at.isoformat()} for u in db.scalars(select(User).order_by(User.id.desc()).limit(200))]


class UserPatch(BaseModel):
    role: str | None = Field(None, pattern="^(customer|support|admin)$")
    is_active: bool | None = None


@router.patch("/users/{uid}")
def patch_user(uid: int, p: UserPatch, db: Session = Depends(get_db), actor=Depends(admin_only)):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "User not found")
    if u.id == actor.id and (p.is_active is False or (p.role and p.role != "admin")):
        raise HTTPException(400, "You cannot remove your own admin access")
    changes = p.model_dump(exclude_none=True)
    for k, v in changes.items():
        setattr(u, k, v)
    audit(db, actor, "user.update", "user", uid, **changes)
    db.commit()
    return {"id": u.id, "role": u.role, "active": u.is_active}


# ---- suppliers ----
def supplier_out(s: Supplier) -> dict:
    return {"id": s.id, "key": s.key, "name": s.name, "type": s.supplier_type, "enabled": s.enabled, "is_simulated": s.is_simulated,
            "evidence_count": s.evidence_count, "trust_factors": s.trust_factors, "trust_score": trust_score(s.trust_factors or {}),
            "trust_state": trust_state(s), "cache_ttl_seconds": s.cache_ttl_seconds,
            "has_credentials": bool(s.encrypted_credentials)}


@router.get("/suppliers")
def suppliers(db: Session = Depends(get_db), _=Depends(staff)):
    out = []
    for s in db.scalars(select(Supplier).order_by(Supplier.id)):
        health = db.execute(select(func.count(), func.avg(SupplierApiLog.latency_ms), func.sum(case((SupplierApiLog.status.in_(("error", "timeout", "circuit_open")), 1), else_=0)))
                            .where(SupplierApiLog.supplier_id == s.id)).one()
        out.append({**supplier_out(s), "calls": health[0], "avg_latency_ms": round(health[1] or 0), "errors": int(health[2] or 0)})
    return out


class SupplierPatch(BaseModel):
    enabled: bool | None = None
    cache_ttl_seconds: int | None = Field(None, ge=0, le=86400)
    trust_factors: dict[str, float] | None = None
    evidence_count: int | None = Field(None, ge=0)
    credentials: dict[str, str] | None = None


@router.patch("/suppliers/{sid}")
def patch_supplier(sid: int, p: SupplierPatch, db: Session = Depends(get_db), actor=Depends(admin_only)):
    s = db.get(Supplier, sid)
    if not s:
        raise HTTPException(404, "Supplier not found")
    changes: dict = {}
    if p.enabled is not None:
        s.enabled = p.enabled
        changes["enabled"] = p.enabled
    if p.cache_ttl_seconds is not None:
        s.cache_ttl_seconds = p.cache_ttl_seconds
        changes["cache_ttl_seconds"] = p.cache_ttl_seconds
    if p.trust_factors is not None:
        keys = {"price_accuracy", "completion", "complaints", "refund_support", "identity"}
        if set(p.trust_factors) - keys or any(not 0 <= v <= 1 for v in p.trust_factors.values()):
            raise HTTPException(400, f"Trust factors must be within {sorted(keys)} and between 0 and 1")
        s.trust_factors = {**s.trust_factors, **p.trust_factors}
        changes["trust_factors"] = p.trust_factors
    if p.evidence_count is not None:
        s.evidence_count = p.evidence_count
        changes["evidence_count"] = p.evidence_count
    if p.credentials is not None:
        import json

        s.encrypted_credentials = encrypt_secret(json.dumps(p.credentials))  # never returned by any endpoint
        changes["credentials"] = "updated"
    # no field here accepts a payment or a boost: ranking cannot be bought
    audit(db, actor, "supplier.update", "supplier", sid, **changes)
    db.commit()
    from app.suppliers.registry import reset_adapters

    reset_adapters()
    return supplier_out(s)


# ---- tickets ----
@router.get("/tickets")
def tickets(db: Session = Depends(get_db), _=Depends(staff)):
    return [{"id": t.id, "category": t.category, "priority": t.priority, "subject": t.subject, "message": t.message, "email": t.email,
             "booking_reference": t.booking_reference, "status": t.status, "outcome": t.outcome, "assigned_to": t.assigned_to,
             "created_at": t.created_at.isoformat()} for t in db.scalars(select(SupportTicket).order_by(SupportTicket.id.desc()).limit(200))]


class TicketPatch(BaseModel):
    status: str | None = Field(None, pattern="^(open|in_progress|escalated|resolved)$")
    outcome: str | None = Field(None, max_length=2000)
    assign_to_me: bool = False


@router.patch("/tickets/{tid}")
def patch_ticket(tid: int, p: TicketPatch, db: Session = Depends(get_db), actor=Depends(staff)):
    t = db.get(SupportTicket, tid)
    if not t:
        raise HTTPException(404, "Ticket not found")
    if p.status:
        t.status = p.status
    if p.outcome is not None:
        t.outcome = p.outcome
    if p.assign_to_me:
        t.assigned_to = actor.id
    audit(db, actor, "ticket.update", "ticket", tid, status=p.status)
    db.commit()
    return {"id": t.id, "status": t.status}


# ---- coupons / banners ----
class CouponIn(BaseModel):
    code: str = Field(min_length=3, max_length=30)
    description: str = Field(max_length=200)
    kind: str = Field(pattern="^(percent|flat)$")
    value: int = Field(gt=0)
    max_discount: int | None = None
    min_spend: int = 0
    first_booking_only: bool = False
    student_only: bool = False
    routes: list[str] = []
    usage_limit: int | None = None
    per_user_limit: int = 1
    valid_to: datetime | None = None
    active: bool = True


@router.get("/coupons")
def coupons(db: Session = Depends(get_db), _=Depends(staff)):
    return [{"id": c.id, "code": c.code, "description": c.description, "kind": c.kind, "value": c.value, "max_discount": c.max_discount,
             "min_spend": c.min_spend, "active": c.active, "usage_limit": c.usage_limit, "routes": c.routes,
             "student_only": c.student_only, "first_booking_only": c.first_booking_only} for c in db.scalars(select(Coupon).order_by(Coupon.id))]


@router.post("/coupons")
def create_coupon(p: CouponIn, db: Session = Depends(get_db), actor=Depends(admin_only)):
    if p.kind == "percent" and p.value > 100:
        raise HTTPException(400, "A percentage cannot exceed 100")
    if db.scalar(select(Coupon).where(Coupon.code == p.code.upper())):
        raise HTTPException(409, "That code already exists")
    c = Coupon(**{**p.model_dump(), "code": p.code.upper()})
    db.add(c)
    audit(db, actor, "coupon.create", "coupon", p.code.upper())
    db.commit()
    return {"id": c.id, "code": c.code}


@router.patch("/coupons/{cid}")
def toggle_coupon(cid: int, active: bool, db: Session = Depends(get_db), actor=Depends(admin_only)):
    c = db.get(Coupon, cid)
    if not c:
        raise HTTPException(404, "Coupon not found")
    c.active = active
    audit(db, actor, "coupon.toggle", "coupon", c.code, active=active)
    db.commit()
    return {"id": c.id, "active": c.active}


class BannerIn(BaseModel):
    title: str = Field(max_length=120)
    body: str = Field(max_length=300)
    link: str | None = Field(None, max_length=200)
    kind: str = Field("promo", pattern="^(promo|seasonal|notice)$")
    active: bool = True


@router.get("/banners")
def banners(db: Session = Depends(get_db), _=Depends(staff)):
    return [{"id": b.id, "title": b.title, "body": b.body, "link": b.link, "kind": b.kind, "active": b.active} for b in db.scalars(select(Banner))]


@router.post("/banners")
def create_banner(p: BannerIn, db: Session = Depends(get_db), actor=Depends(admin_only)):
    if p.link and not (p.link.startswith("/") or p.link.startswith("https://")):
        raise HTTPException(400, "Links must be relative or https")
    b = Banner(**p.model_dump())
    db.add(b)
    audit(db, actor, "banner.create", "banner", p.title)
    db.commit()
    return {"id": b.id}


@router.delete("/banners/{bid}")
def delete_banner(bid: int, db: Session = Depends(get_db), actor=Depends(admin_only)):
    b = db.get(Banner, bid)
    if not b:
        raise HTTPException(404, "Banner not found")
    db.delete(b)
    audit(db, actor, "banner.delete", "banner", bid)
    db.commit()
    return {"deleted": True}


# ---- reference data ----
class AirportIn(BaseModel):
    iata: str = Field(min_length=3, max_length=3)
    name: str
    city: str
    country: str = Field(min_length=2, max_length=2)
    country_name: str
    timezone: str
    lat: float
    lon: float
    tags: list[str] = []


@router.get("/airports")
def airports(db: Session = Depends(get_db), _=Depends(staff)):
    return [{"iata": a.iata, "name": a.name, "city": a.city, "country": a.country} for a in db.scalars(select(Airport).order_by(Airport.iata))]


@router.post("/airports")
def upsert_airport(p: AirportIn, db: Session = Depends(get_db), actor=Depends(admin_only)):
    from zoneinfo import ZoneInfo

    try:
        ZoneInfo(p.timezone)
    except Exception as exc:
        raise HTTPException(400, "Unknown timezone") from exc
    data = {**p.model_dump(), "iata": p.iata.upper()}
    a = db.get(Airport, data["iata"])
    if a:
        for k, v in data.items():
            setattr(a, k, v)
    else:
        db.add(Airport(**data))
    audit(db, actor, "airport.upsert", "airport", data["iata"])
    db.commit()
    return {"iata": data["iata"]}


@router.get("/airlines")
def airlines(db: Session = Depends(get_db), _=Depends(staff)):
    return [{"code": a.code, "name": a.name, "country": a.country} for a in db.scalars(select(Airline).order_by(Airline.code))]


@router.get("/audit-logs")
def audit_logs(db: Session = Depends(get_db), _=Depends(admin_only)):
    return [{"id": a.id, "actor_id": a.actor_id, "actor_role": a.actor_role, "action": a.action, "entity": a.entity, "entity_id": a.entity_id,
             "detail": a.detail, "created_at": a.created_at.isoformat()} for a in db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(200))]


@router.get("/export/bookings.csv")
def export_bookings(db: Session = Depends(get_db), actor=Depends(admin_only)):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["reference", "status", "payment_status", "total_inr", "simulated", "created_at"])
    for b in db.scalars(select(Booking).order_by(Booking.id)):
        # CSV formula injection guard is unnecessary here: no free-text fields are exported
        w.writerow([b.reference, b.status, b.payment_status, f"{b.grand_total / 100:.2f}", b.is_simulated, b.created_at.isoformat()])
    audit(db, actor, "export.bookings", "booking", None)
    db.commit()
    return Response(buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=bookings.csv"})
