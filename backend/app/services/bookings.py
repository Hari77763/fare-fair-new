"""Booking creation and servicing.

Critical rules implemented here (see documentation/architecture.md):
  - fare revalidation immediately before the booking is created
  - atomic seat holds: a unique constraint prevents two bookings holding the same seat
  - idempotent creation via idempotency_key
  - explicit booking states: pending, confirmed, ticketed, failed, cancelled, changed, refunded
  - passenger validation (age bands, document rules) and complete price disclosure before payment"""
import secrets
from datetime import date, timedelta

from fastapi import HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from app import reference as ref
from app.core.security import encrypt_secret
from app.core.timeutil import ensure_utc, now
from app.models import (
    Booking,
    BookingAddon,
    BookingItem,
    BookingPassenger,
    Coupon,
    CouponUsage,
    FareProduct,
    Journey,
    LoyaltyTransaction,
    Refund,
    SeatAssignment,
    SupplierOffer,
    User,
)
from app.schemas.booking import BookingIn
from app.services.notify import audit, notify
from app.services.seats import ADDON_INDEX, new_hold_deadline, seat_map
from app.verification import verify_offer

REF_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def new_reference(db: Session) -> str:
    while True:
        r = "".join(secrets.choice(REF_ALPHABET) for _ in range(6))
        if not db.scalar(select(Booking.id).where(Booking.reference == r)):
            return r


def age_band(dob: date, on: date) -> str:
    years = on.year - dob.year - ((on.month, on.day) < (dob.month, dob.day))
    return "infant" if years < 2 else "child" if years < 12 else "adult"


def load_offers(db: Session, ids: list[int]) -> list[SupplierOffer]:
    rows = db.scalars(select(SupplierOffer).where(SupplierOffer.id.in_(ids)).options(
        joinedload(SupplierOffer.fare_product).joinedload(FareProduct.journey).selectinload(Journey.segments),
        joinedload(SupplierOffer.supplier))).unique().all()
    by_id = {o.id: o for o in rows}
    if len(by_id) != len(set(ids)):
        raise HTTPException(404, "One of the selected offers no longer exists. Please search again.")
    return [by_id[i] for i in ids]


def validate_passengers(p: BookingIn, offers: list[SupplierOffer]) -> None:
    pax_key = {o.pax_key for o in offers}
    if len(pax_key) != 1:
        raise HTTPException(400, "All selected offers must be priced for the same travellers")
    a, c, i = map(int, next(iter(pax_key)).split("-"))
    counts = {"adult": 0, "child": 0, "infant": 0}
    for pax in p.passengers:
        counts[pax.type] += 1
    if (counts["adult"], counts["child"], counts["infant"]) != (a, c, i):
        raise HTTPException(400, f"The fare was priced for {a} adult(s), {c} child(ren) and {i} infant(s). Passenger details must match.")
    first_dep = ensure_utc(offers[0].fare_product.journey.departure_utc).date()
    last_arr = ensure_utc(offers[-1].fare_product.journey.arrival_utc).date()
    international = any(
        not ref.is_domestic(o.fare_product.journey.origin, o.fare_product.journey.destination) for o in offers)
    for idx, pax in enumerate(p.passengers, start=1):
        band = age_band(pax.date_of_birth, first_dep)
        if band != pax.type:
            raise HTTPException(400, f"Passenger {idx} is {band} on the travel date, not {pax.type}. Check the date of birth.")
        if pax.date_of_birth > date.today():
            raise HTTPException(400, f"Passenger {idx}: date of birth is in the future")
        if international:
            if not (pax.nationality and pax.passport_number and pax.passport_expiry):
                raise HTTPException(400, f"Passenger {idx}: nationality, passport number and expiry are required for international travel")
            if pax.passport_expiry < last_arr + timedelta(days=180):
                raise HTTPException(400, f"Passenger {idx}: the passport should be valid for at least 6 months after travel. Check entry rules for your destination.")


def coupon_discount(db: Session, code: str, user: User | None, offers: list[SupplierOffer], fare_total: int) -> tuple[Coupon, int]:
    c = db.scalar(select(Coupon).where(func.upper(Coupon.code) == code.strip().upper()))
    if not c or not c.active:
        raise HTTPException(400, "This coupon code is not valid")
    t = now()
    if c.valid_from and ensure_utc(c.valid_from) > t or c.valid_to and ensure_utc(c.valid_to) < t:
        raise HTTPException(400, "This coupon is not valid on the booking date")
    if fare_total < c.min_spend:
        raise HTTPException(400, f"Minimum spend for this coupon is ₹{c.min_spend / 100:,.0f}")
    if c.student_only and not (user and user.is_student):
        raise HTTPException(400, "This coupon is for verified students")
    routes = {f"{o.fare_product.journey.origin}-{o.fare_product.journey.destination}" for o in offers}
    if c.routes and not routes & set(c.routes):
        raise HTTPException(400, "This coupon does not apply to the selected route")
    carriers = {s.marketing_carrier for o in offers for s in o.fare_product.journey.segments}
    if c.airlines and not carriers & set(c.airlines):
        raise HTTPException(400, "This coupon does not apply to the selected airline")
    used = db.scalar(select(func.count(CouponUsage.id)).where(CouponUsage.coupon_id == c.id)) or 0
    if c.usage_limit is not None and used >= c.usage_limit:
        raise HTTPException(400, "This coupon has reached its redemption limit")
    if c.budget is not None:
        spent = db.scalar(select(func.coalesce(func.sum(CouponUsage.discount), 0)).where(CouponUsage.coupon_id == c.id)) or 0
        if spent >= c.budget:
            raise HTTPException(400, "This campaign has ended")
    if user:
        mine = db.scalar(select(func.count(CouponUsage.id)).where(CouponUsage.coupon_id == c.id, CouponUsage.user_id == user.id)) or 0
        if mine >= c.per_user_limit:
            raise HTTPException(400, "You have already used this coupon")
        if c.first_booking_only and db.scalar(select(func.count(Booking.id)).where(
                Booking.user_id == user.id, Booking.status.in_(("ticketed", "confirmed")))):
            raise HTTPException(400, "This coupon is for first bookings only")
    elif c.first_booking_only or c.student_only:
        raise HTTPException(400, "Sign in to use this coupon")
    discount = fare_total * c.value // 100 if c.kind == "percent" else c.value
    if c.max_discount is not None:
        discount = min(discount, c.max_discount)
    return c, max(0, min(discount, fare_total))


async def create_booking(db: Session, p: BookingIn, user: User | None) -> Booking:
    if not p.accept_terms:
        raise HTTPException(400, "You must accept the fare and booking conditions to continue")
    if p.idempotency_key:
        existing = db.scalar(select(Booking).where(Booking.idempotency_key == p.idempotency_key))
        if existing:
            return existing
    offers = load_offers(db, p.offer_ids)
    for o in offers:
        if not (o.supplier.is_simulated and o.supplier.capabilities.get("booking")):
            raise HTTPException(400, f"{o.seller_name} sells this fare directly. Continue to the seller to book it; FareFair cannot book it.")
    for a, b in zip(offers, offers[1:], strict=False):
        if ensure_utc(b.fare_product.journey.departure_utc) <= ensure_utc(a.fare_product.journey.arrival_utc):
            raise HTTPException(400, "Flights in a multi-leg trip must be in date order")
    validate_passengers(p, offers)

    # 1. revalidate fare and availability before creating the booking
    changed = []
    for o in offers:
        old_total = o.total_price
        res = await verify_offer(db, o)
        if res["status"] == "unavailable":
            raise HTTPException(409, detail={"code": "offer_unavailable", "message": f"{o.seller_name} could not confirm this fare. Choose another offer.", "offer_id": o.id})
        if res["status"] != "verified":
            raise HTTPException(409, detail={"code": "not_verified", "message": "We could not reconfirm this fare. Please try again.", "offer_id": o.id})
        if res.get("changed"):
            changed.append({"offer_id": o.id, "old_total": old_total, "new_total": o.total_price})
    fare_total = sum(o.total_price for o in offers)
    if (p.expected_total is not None and p.expected_total != fare_total) or changed:
        raise HTTPException(409, detail={"code": "price_changed", "message": "The seller confirmed a different price. Please review the new total.",
                                         "old_total": p.expected_total, "new_total": fare_total, "changes": changed})

    # 2. coupon, add-ons
    discount, coupon = 0, None
    if p.coupon_code:
        coupon, discount = coupon_discount(db, p.coupon_code, user, offers, fare_total)
    addons_total, addon_rows = 0, []
    for a in p.addons:
        meta = ADDON_INDEX.get(a.code)
        if not meta:
            raise HTTPException(400, f"Unknown add-on: {a.code}")
        if a.passenger_index is not None and a.passenger_index >= len(p.passengers):
            raise HTTPException(400, "Add-on refers to a passenger that does not exist")
        qty = 1
        price = meta["price"] * qty
        addons_total += price
        addon_rows.append((a, meta, price))

    booking = Booking(
        reference=new_reference(db), idempotency_key=p.idempotency_key, user_id=user.id if user else None,
        status="pending", payment_status="initiated", is_simulated=all(o.supplier.is_simulated for o in offers),
        currency=offers[0].currency, fare_total=fare_total, addons_total=addons_total, seats_total=0,
        discount_total=discount, grand_total=0, coupon_code=coupon.code if coupon else None,
        contact_email=str(p.contact_email), contact_phone=p.contact_phone,
        gst_details=p.gst.model_dump() if p.gst else None, hold_expires_at=new_hold_deadline(),
    )
    db.add(booking)
    db.flush()
    for i, o in enumerate(offers):
        fp = o.fare_product
        booking.items.append(BookingItem(
            offer_id=o.id, journey_id=fp.journey_id, leg_index=i, price=o.total_price,
            snapshot={"seller": o.seller_name, "fare_family": fp.fare_family, "checked_bag_kg": fp.checked_bag_kg,
                      "refundable": fp.refundable, "cancellation_fee": fp.cancellation_fee_minor, "change_fee": fp.change_fee_minor,
                      "base_fare": o.base_fare, "taxes": o.taxes, "supplier_fee": o.supplier_fee, "payment_fee": o.payment_fee,
                      "other_fees": o.other_mandatory_fees}))
    pax_rows = []
    for pax in p.passengers:
        row = BookingPassenger(
            type=pax.type, first_name=pax.first_name, middle_name=pax.middle_name, last_name=pax.last_name,
            date_of_birth=pax.date_of_birth, gender=pax.gender, nationality=pax.nationality,
            passport_number_enc=encrypt_secret(pax.passport_number) if pax.passport_number else None,
            passport_expiry=pax.passport_expiry, frequent_flyer=pax.frequent_flyer, special_requests=pax.special_requests)
        booking.passengers.append(row)
        pax_rows.append(row)
    db.flush()
    for a, meta, price in addon_rows:
        booking.addons.append(BookingAddon(
            passenger_id=pax_rows[a.passenger_index].id if a.passenger_index is not None else None,
            code=meta["code"], label=meta["label"], price=price, refundable=meta["refundable"]))

    # 3. atomic seat holds (unique constraint on journey + segment + seat)
    seats_total = 0
    maps: dict = {}
    for s in p.seats:
        if s.passenger_index >= len(pax_rows) or s.leg_index >= len(offers):
            raise HTTPException(400, "Seat selection refers to a passenger or flight that does not exist")
        pax = pax_rows[s.passenger_index]
        if pax.type == "infant":
            raise HTTPException(400, "Infants travel on an adult's lap and do not need a seat")
        journey = offers[s.leg_index].fare_product.journey
        seg = next((x for x in journey.segments if x.position == s.segment_position), None)
        if not seg:
            raise HTTPException(400, "Invalid flight segment for seat selection")
        key = (journey.id, seg.position)
        maps.setdefault(key, {x["seat"]: x for x in seat_map(db, journey.id, seg)["seats"]})
        info = maps[key].get(s.seat)
        if not info:
            raise HTTPException(400, f"Seat {s.seat} does not exist on this aircraft")
        if info["state"] != "available":
            raise HTTPException(409, detail={"code": "seat_unavailable", "message": f"Seat {s.seat} is no longer available", "seat": s.seat})
        if info["type"] == "exit_row" and (pax.type != "adult" or "wheelchair" in " ".join(pax.special_requests).lower()):
            raise HTTPException(400, f"Seat {s.seat} is an exit row and is not available to this passenger")
        try:
            with db.begin_nested():
                db.add(SeatAssignment(booking_id=booking.id, passenger_id=pax.id, journey_id=journey.id,
                                      segment_position=seg.position, seat=s.seat, price=info["price"], status="held"))
                db.flush()
        except IntegrityError as exc:
            raise HTTPException(409, detail={"code": "seat_unavailable", "message": f"Seat {s.seat} was just taken", "seat": s.seat}) from exc
        seats_total += info["price"]
    booking.seats_total = seats_total
    booking.grand_total = fare_total + addons_total + seats_total - discount
    audit(db, user, "booking.create", "booking", booking.reference, total=booking.grand_total)
    db.commit()
    return booking


def get_booking(db: Session, reference: str) -> Booking:
    b = db.scalar(select(Booking).where(Booking.reference == reference.upper()).options(
        selectinload(Booking.items), selectinload(Booking.passengers), selectinload(Booking.addons),
        selectinload(Booking.seats), selectinload(Booking.payments), selectinload(Booking.refunds)))
    if not b:
        raise HTTPException(404, "Booking not found")
    return b


def authorize_booking(b: Booking, user: User | None, email: str | None) -> None:
    """A booking is visible to its owner, staff, or someone who supplies the matching contact email."""
    if user and (b.user_id == user.id or user.role in ("admin", "support")):
        return
    if email and email.strip().lower() == b.contact_email.lower():
        return
    raise HTTPException(404, "Booking not found")  # same response as missing, to avoid leaking references


def finalize_ticketing(db: Session, b: Booking) -> None:
    """Called only from the verified payment webhook."""
    b.status = "confirmed"
    b.pnr = "".join(secrets.choice(REF_ALPHABET) for _ in range(6))  # simulated PNR
    b.status = "ticketed"  # simulated supplier ticketing is instantaneous
    b.hold_expires_at = None
    for s in b.seats:
        s.status = "confirmed"
    for a in b.addons:
        a.status = "confirmed"
    if b.coupon_code:
        c = db.scalar(select(Coupon).where(Coupon.code == b.coupon_code))
        if c:
            db.add(CouponUsage(coupon_id=c.id, user_id=b.user_id, booking_id=b.id, discount=b.discount_total))
    if b.user_id:
        user = db.get(User, b.user_id)
        points = b.grand_total // 10000  # 1 point per ₹100
        if user and points:
            user.loyalty_points += points
            db.add(LoyaltyTransaction(user_id=user.id, points=points, reason="booking", booking_id=b.id))
    notify(db, user_id=b.user_id, to=b.contact_email, kind="booking_ticketed",
           subject=f"Your simulated booking {b.reference} is confirmed",
           body=f"Booking {b.reference} (PNR {b.pnr}) is ticketed. This is a demonstration booking; no real ticket was issued.")


# ---- cancellation and refunds ----
def quote_cancellation(b: Booking) -> dict:
    lines, fare_refund, fees_kept = [], 0, 0
    for item in b.items:
        s = item.snapshot
        gross = s["base_fare"] + s["taxes"]
        if s["refundable"]:
            fee = min(s.get("cancellation_fee") or 0, gross)
            refund = gross - fee
            note = "Refundable fare: cancellation fee applies"
        else:
            fee, refund = s["base_fare"], s["taxes"]
            note = "Non-refundable fare: only government taxes are refunded"
        kept = s["supplier_fee"] + s["payment_fee"] + s["other_fees"]
        fare_refund += refund
        fees_kept += fee + kept
        lines.append({"leg": item.leg_index, "seller": s["seller"], "refund": refund, "cancellation_fee": fee,
                      "non_refundable_fees": kept, "note": note})
    ratio = (b.fare_total - b.discount_total) / b.fare_total if b.fare_total else 1
    fare_refund = round(fare_refund * ratio)
    addons_refund = sum(a.price for a in b.addons if a.refundable and a.status != "cancelled")
    seats_refund = b.seats_total
    total = min(fare_refund + addons_refund + seats_refund, b.grand_total)
    return {"lines": lines, "fare_refund": fare_refund, "addons_refund": addons_refund, "seats_refund": seats_refund,
            "total_refund": total, "total_fees_retained": b.grand_total - total, "currency": b.currency,
            "note": "Refund amount follows the fare rules of the airline and seller. Fees are shown before you confirm."}


def cancel_booking(db: Session, b: Booking, actor: User | None) -> Refund | None:
    if b.status not in ("pending", "confirmed", "ticketed"):
        raise HTTPException(409, f"A {b.status} booking cannot be cancelled")
    first_dep = min(ensure_utc(i.snapshot and db.get(Journey, i.journey_id).departure_utc) for i in b.items)
    if first_dep < now():
        raise HTTPException(409, "This trip has already departed and can no longer be cancelled online")
    db.execute(delete(SeatAssignment).where(SeatAssignment.booking_id == b.id))
    refund = None
    if b.payment_status == "succeeded" and b.status in ("confirmed", "ticketed"):
        q = quote_cancellation(b)
        payment = next((p for p in b.payments if p.status == "succeeded"), None)
        refund = Refund(booking_id=b.id, payment_id=payment.id if payment else None, amount=q["total_refund"],
                        cancellation_fee=q["total_fees_retained"], status="requested", breakdown=q)
        b.refunds.append(refund)
    b.status = "cancelled"
    for a in b.addons:
        a.status = "cancelled"
    audit(db, actor, "booking.cancel", "booking", b.reference, refund=refund.amount if refund else 0)
    notify(db, user_id=b.user_id, to=b.contact_email, kind="booking_cancelled", subject=f"Booking {b.reference} cancelled",
           body="Your booking was cancelled." + (f" A refund of ₹{refund.amount / 100:,.0f} has been requested." if refund else ""))
    db.commit()
    return refund


def refresh_refunds(db: Session, b: Booking) -> None:
    """Simulated gateway: refunds move requested -> processing -> completed. A real integration would
    update these states from refund webhooks instead."""
    changed = False
    for r in b.refunds:
        age = (now() - ensure_utc(r.created_at)).total_seconds()
        if r.status == "requested" and age > 5:
            r.status, changed = "processing", True
        if r.status == "processing" and age > 20:
            r.status, changed = "completed", True
            b.status, b.payment_status = "refunded", "refunded"
            for p in b.payments:
                if p.status == "succeeded":
                    p.status = "refunded"
            notify(db, user_id=b.user_id, to=b.contact_email, kind="refund_completed", subject=f"Refund for {b.reference} completed",
                   body=f"A refund of ₹{r.amount / 100:,.0f} was issued to your original payment method.")
    if changed:
        db.commit()
