"""Payments. Never stores card data. The browser's success screen is never trusted: a booking is ticketed only
by a webhook whose HMAC signature has been verified server-side, and webhooks are processed idempotently.

PAYMENTS_MODE=simulated runs a fake gateway that signs its own events and posts them through the same
handler a real gateway (Razorpay, Stripe) would use. No money moves in simulated mode."""
import json
import secrets

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import sign_payload, verify_signature
from app.core.timeutil import ensure_utc, now
from app.models import Booking, Payment, WebhookEvent
from app.services.bookings import finalize_ticketing
from app.services.notify import audit, notify


def initiate_payment(db: Session, b: Booking, method: str, idempotency_key: str) -> Payment:
    existing = db.scalar(select(Payment).where(Payment.idempotency_key == idempotency_key))
    if existing:  # safe retry: same key returns the same payment, never a second charge
        if existing.booking_id != b.id:
            raise HTTPException(409, "This idempotency key belongs to another booking")
        return existing
    if b.status != "pending":
        raise HTTPException(409, f"This booking is {b.status} and cannot be paid")
    if b.hold_expires_at and ensure_utc(b.hold_expires_at) < now():
        raise HTTPException(409, "The payment window for this booking has expired. Please search again.")
    if any(p.status in ("succeeded", "pending") for p in b.payments):
        raise HTTPException(409, "A payment for this booking is already in progress or complete")
    p = Payment(booking_id=b.id, idempotency_key=idempotency_key, provider=get_settings().payments_mode, method=method,
                status="pending", amount=b.grand_total, currency=b.currency, provider_ref=f"sim_{secrets.token_hex(8)}")
    db.add(p)
    b.payment_status = "pending"
    audit(db, None, "payment.initiate", "booking", b.reference, amount=p.amount, method=method)
    db.commit()
    return p


def simulate_gateway(db: Session, p: Payment, outcome: str) -> dict:
    """Stand-in for the gateway: builds a signed event and delivers it to the real webhook handler."""
    if get_settings().payments_mode != "simulated":
        raise HTTPException(404, "Not found")
    event = {"event_id": f"evt_{secrets.token_hex(8)}", "type": {"success": "payment.succeeded", "failure": "payment.failed", "reversal": "payment.reversed"}[outcome],
             "provider_ref": p.provider_ref, "amount": p.amount, "currency": p.currency,
             "failure_reason": "Declined by the (simulated) bank" if outcome == "failure" else None}
    raw = json.dumps(event, separators=(",", ":")).encode()
    return handle_webhook(db, raw, sign_payload(raw))


def handle_webhook(db: Session, raw: bytes, signature: str) -> dict:
    if not verify_signature(raw, signature):
        raise HTTPException(400, "Invalid webhook signature")
    event = json.loads(raw)
    if db.get(WebhookEvent, event["event_id"]):
        return {"status": "duplicate"}
    db.add(WebhookEvent(event_id=event["event_id"], provider=get_settings().payments_mode, payload=event))
    payment = db.scalar(select(Payment).where(Payment.provider_ref == event["provider_ref"]))
    if not payment:
        db.commit()
        return {"status": "unknown_payment"}
    if event["amount"] != payment.amount:  # amount tampering or mismatch: never ticket
        payment.status, payment.failure_reason = "failed", "Amount mismatch"
        db.commit()
        return {"status": "amount_mismatch"}
    booking = db.get(Booking, payment.booking_id)
    kind = event["type"]
    if kind == "payment.succeeded" and payment.status in ("pending", "initiated"):
        if booking.status != "pending":  # expired or cancelled while paying: flag for reversal, do not ticket
            payment.status = "reversed"
            booking.payment_status = "reversed"
            notify(db, user_id=booking.user_id, to=booking.contact_email, kind="payment_reversed",
                   subject=f"Payment for {booking.reference} will be reversed",
                   body="Your payment arrived after the booking window closed. It will be returned to you.")
        else:
            payment.status, booking.payment_status = "succeeded", "succeeded"
            finalize_ticketing(db, booking)
    elif kind == "payment.failed" and payment.status in ("pending", "initiated"):
        payment.status, payment.failure_reason = "failed", event.get("failure_reason")
        booking.payment_status = "failed"  # booking stays pending so the customer can retry until the hold expires
        notify(db, user_id=booking.user_id, to=booking.contact_email, kind="payment_failed",
               subject=f"Payment for {booking.reference} failed", body="Your payment did not go through. You can try again before the hold expires.")
    elif kind == "payment.reversed":
        payment.status, booking.payment_status = "reversed", "reversed"
    db.commit()
    return {"status": "processed", "payment_status": payment.status, "booking_status": booking.status}
