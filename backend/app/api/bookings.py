import json

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import reference as ref
from app.core.config import get_settings
from app.core.db import get_db
from app.core.security import current_user, decrypt_secret, optional_user, rate_limit
from app.models import Booking, Journey, Payment, SupportTicket
from app.ranking import journey_dict
from app.schemas.booking import BookingIn, ChangeRequestIn, CouponCheckIn, LookupIn, PaymentInitIn
from app.services import bookings as svc
from app.services.notify import audit
from app.services.payments import handle_webhook, initiate_payment, simulate_gateway
from app.services.seats import ADDONS, release_expired_holds, seat_map

router = APIRouter(tags=["bookings"])
settings = get_settings()


def booking_out(db: Session, b: Booking, detail: bool = True) -> dict:
    items = []
    for it in b.items:
        j = db.get(Journey, it.journey_id)
        items.append({"leg_index": it.leg_index, "offer_id": it.offer_id, "price": it.price, "fare": it.snapshot,
                      "journey": journey_dict(j) if detail else {"origin": j.origin, "destination": j.destination,
                                                                  "departure_utc": j.departure_utc.isoformat()}})
    out = {
        "reference": b.reference, "status": b.status, "payment_status": b.payment_status, "is_simulated": b.is_simulated,
        "pnr": b.pnr, "currency": b.currency,
        "totals": {"fare": b.fare_total, "addons": b.addons_total, "seats": b.seats_total, "discount": b.discount_total,
                   "grand_total": b.grand_total, "farefair_fee": 0},
        "coupon_code": b.coupon_code, "contact_email": b.contact_email, "contact_phone": b.contact_phone,
        "hold_expires_at": b.hold_expires_at.isoformat() if b.hold_expires_at else None,
        "created_at": b.created_at.isoformat(), "items": items,
        "passengers": [{"id": p.id, "type": p.type, "first_name": p.first_name, "middle_name": p.middle_name, "last_name": p.last_name,
                        "date_of_birth": p.date_of_birth.isoformat(), "gender": p.gender, "nationality": p.nationality,
                        "passport_last4": decrypt_secret(p.passport_number_enc)[-4:] if p.passport_number_enc else None,
                        "frequent_flyer": p.frequent_flyer} for p in b.passengers],
        "seats": [{"passenger_id": s.passenger_id, "journey_id": s.journey_id, "segment_position": s.segment_position, "seat": s.seat,
                   "price": s.price, "status": s.status} for s in b.seats],
        "addons": [{"code": a.code, "label": a.label, "price": a.price, "refundable": a.refundable, "status": a.status} for a in b.addons],
        "payments": [{"id": p.id, "method": p.method, "status": p.status, "amount": p.amount, "provider": p.provider,
                      "failure_reason": p.failure_reason} for p in b.payments],
        "refunds": [{"id": r.id, "status": r.status, "amount": r.amount, "cancellation_fee": r.cancellation_fee,
                     "created_at": r.created_at.isoformat()} for r in b.refunds],
        "can_cancel": b.status in ("pending", "confirmed", "ticketed"),
        "notice": "Demonstration booking. No real ticket has been issued." if b.is_simulated else None,
    }
    return out


@router.get("/addons")
def addons():
    return {"addons": ADDONS, "note": "Add-ons are only confirmed when the airline or supplier confirms them. Prices are in minor units (paise).",
            "is_simulated": True}


@router.get("/offers/{offer_id}/seatmap")
def offer_seatmap(offer_id: int, segment: int = 0, db: Session = Depends(get_db)):
    release_expired_holds(db)
    offer = svc.load_offers(db, [offer_id])[0]
    seg = next((s for s in offer.fare_product.journey.segments if s.position == segment), None)
    if not seg:
        raise HTTPException(404, "Segment not found")
    return seat_map(db, offer.fare_product.journey_id, seg)


@router.post("/coupons/validate")
def validate_coupon(p: CouponCheckIn, db: Session = Depends(get_db), user=Depends(optional_user)):
    offers = svc.load_offers(db, p.offer_ids)
    total = sum(o.total_price for o in offers)
    c, discount = svc.coupon_discount(db, p.code, user, offers, total)
    return {"code": c.code, "description": c.description, "discount": discount, "new_fare_total": total - discount}


@router.post("/bookings")
async def create_booking(p: BookingIn, request: Request, db: Session = Depends(get_db), user=Depends(optional_user)):
    rate_limit(request, 20, "booking")
    release_expired_holds(db)
    b = await svc.create_booking(db, p, user)
    return booking_out(db, svc.get_booking(db, b.reference))


@router.get("/bookings")
def my_bookings(user=Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Booking).where(Booking.user_id == user.id).order_by(Booking.id.desc())).all()
    out = []
    for b in rows:
        svc.refresh_refunds(db, svc.get_booking(db, b.reference))
        out.append(booking_out(db, svc.get_booking(db, b.reference)))
    return out


@router.post("/bookings/lookup")
def lookup(p: LookupIn, request: Request, db: Session = Depends(get_db)):
    """Retrieve a booking by reference plus the contact email used when booking."""
    rate_limit(request, 10, "lookup")
    b = svc.get_booking(db, p.reference)
    svc.authorize_booking(b, None, p.email)
    svc.refresh_refunds(db, b)
    return booking_out(db, svc.get_booking(db, p.reference))


def _load(db: Session, reference: str, user, email: str | None) -> Booking:
    release_expired_holds(db)
    b = svc.get_booking(db, reference)
    svc.authorize_booking(b, user, email)
    svc.refresh_refunds(db, b)
    return svc.get_booking(db, reference)


@router.get("/bookings/{reference}")
def get_booking(reference: str, email: str | None = None, db: Session = Depends(get_db), user=Depends(optional_user)):
    return booking_out(db, _load(db, reference, user, email))


@router.get("/bookings/{reference}/cancellation-quote")
def cancellation_quote(reference: str, email: str | None = None, db: Session = Depends(get_db), user=Depends(optional_user)):
    b = _load(db, reference, user, email)
    if b.payment_status != "succeeded":
        return {"total_refund": 0, "note": "No payment has been taken for this booking, so there is nothing to refund.", "lines": []}
    return svc.quote_cancellation(b)


@router.post("/bookings/{reference}/cancel")
def cancel(reference: str, email: str | None = None, db: Session = Depends(get_db), user=Depends(optional_user)):
    b = _load(db, reference, user, email)
    refund = svc.cancel_booking(db, b, user)
    out = booking_out(db, svc.get_booking(db, reference))
    out["refund"] = {"amount": refund.amount, "status": refund.status, "breakdown": refund.breakdown} if refund else None
    return out


@router.post("/bookings/{reference}/change-request")
def change_request(reference: str, p: ChangeRequestIn, db: Session = Depends(get_db), user=Depends(optional_user)):
    b = _load(db, reference, user, p.email)
    if b.status != "ticketed":
        raise HTTPException(409, "Only ticketed bookings can be changed")
    fees = []
    for it in b.items:
        fee = it.snapshot.get("change_fee")
        fees.append({"leg": it.leg_index, "allowed": fee is not None, "change_fee": fee})
    if not any(f["allowed"] for f in fees):
        raise HTTPException(409, "This fare does not allow changes. You can cancel instead, subject to the fare rules.")
    ticket = SupportTicket(user_id=user.id if user else None, email=b.contact_email, category="change", priority="normal",
                           booking_reference=b.reference, subject=f"Change request for {b.reference}",
                           message=f"{p.reason}\nRequested date: {p.new_departure_date or 'not given'}\nQuoted change fees: {json.dumps(fees)}")
    db.add(ticket)
    audit(db, user, "booking.change_request", "booking", b.reference)
    db.commit()
    return {"ticket_id": ticket.id, "change_fees": fees,
            "note": "Your request was recorded. Any fare difference and the final fee are confirmed by the seller before anything changes, and you will be asked to approve them."}


@router.get("/bookings/{reference}/invoice")
def invoice(reference: str, email: str | None = None, db: Session = Depends(get_db), user=Depends(optional_user)):
    b = _load(db, reference, user, email)
    if b.payment_status not in ("succeeded", "refunded"):
        raise HTTPException(409, "An invoice is available after payment succeeds")
    lines = [{"description": f"Flight {it.snapshot['fare_family']} fare, sold by {it.snapshot['seller']}", "base": it.snapshot["base_fare"],
              "taxes": it.snapshot["taxes"], "fees": it.snapshot["supplier_fee"] + it.snapshot["payment_fee"] + it.snapshot["other_fees"]}
             for it in b.items]
    return {"invoice_number": f"FF-{b.reference}", "issued_at": b.updated_at.isoformat(), "reference": b.reference, "currency": b.currency,
            "lines": lines, "seats": b.seats_total, "addons": b.addons_total, "discount": b.discount_total, "total": b.grand_total,
            "gst_details": b.gst_details, "payments": [{"method": p.method, "status": p.status, "amount": p.amount} for p in b.payments],
            "seller_notice": "FareFair compares fares and charges no fee. The seller named on each line issues the ticket.",
            "is_simulated": b.is_simulated}


@router.get("/bookings/{reference}/ticket")
def eticket(reference: str, email: str | None = None, db: Session = Depends(get_db), user=Depends(optional_user)):
    b = _load(db, reference, user, email)
    if b.status != "ticketed":  # e-ticket only after ticketing is confirmed
        raise HTTPException(409, "Your e-ticket is available once the booking is ticketed")
    out = booking_out(db, b)
    seat_by_pax = {}
    for s in out["seats"]:
        seat_by_pax.setdefault(s["passenger_id"], []).append(s["seat"])
    out["passengers"] = [{**p, "seats": seat_by_pax.get(p["id"], [])} for p in out["passengers"]]
    out["support"] = {"email": "support@farefair.example", "hours": "24/7 (simulated)"}
    out["reminders"] = ["Check in with the airline before the check-in deadline.", "Carry valid photo ID, and passport and visa for international trips.",
                        "Names must match your travel documents."]
    return out


# ---- payments ----
@router.post("/payments/initiate")
def pay_initiate(p: PaymentInitIn, db: Session = Depends(get_db), user=Depends(optional_user)):
    b = svc.get_booking(db, p.booking_reference)
    if user is None or not (b.user_id == user.id or user.role in ("admin", "support")):
        if b.user_id is not None:
            raise HTTPException(404, "Booking not found")  # guest bookings are payable by whoever holds the reference
    pay = initiate_payment(db, b, p.method, p.idempotency_key)
    return {"payment_id": pay.id, "status": pay.status, "amount": pay.amount, "currency": pay.currency, "provider": pay.provider,
            "provider_ref": pay.provider_ref, "simulated": settings.payments_mode == "simulated",
            "next": "Complete payment with the provider. Your booking is only confirmed after the provider's signed webhook is verified."}


@router.post("/payments/{payment_id}/simulate")
def pay_simulate(payment_id: int, outcome: str, db: Session = Depends(get_db)):
    """Simulated gateway only. Delivers a signed event through the same webhook handler a real gateway uses."""
    if settings.payments_mode != "simulated" or outcome not in ("success", "failure", "reversal"):
        raise HTTPException(404, "Not found")
    pay = db.get(Payment, payment_id)
    if not pay:
        raise HTTPException(404, "Payment not found")
    return simulate_gateway(db, pay, outcome)


@router.post("/webhooks/payments")
async def payments_webhook(request: Request, db: Session = Depends(get_db)):
    raw = await request.body()
    return handle_webhook(db, raw, request.headers.get("x-signature", ""))


@router.get("/payments/{payment_id}")
def pay_status(payment_id: int, db: Session = Depends(get_db)):
    pay = db.get(Payment, payment_id)
    if not pay:
        raise HTTPException(404, "Payment not found")
    b = db.get(Booking, pay.booking_id)
    return {"payment_id": pay.id, "status": pay.status, "booking_reference": b.reference, "booking_status": b.status,
            "failure_reason": pay.failure_reason}


_ = ref
