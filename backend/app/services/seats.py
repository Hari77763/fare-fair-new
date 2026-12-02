"""Simulated seat maps and add-on catalogue.

Real seat maps come from the airline or supplier. These maps are generated for development and are labelled
simulated in API responses; availability is rechecked in the database transaction when seats are held."""
import hashlib
import random
from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.timeutil import ensure_utc, now
from app.models import Booking, FlightSegment, SeatAssignment

LAYOUTS = {"narrow": ("ABC", "DEF"), "wide": ("ABC", "DEFG", "HJK")}


def _layout(aircraft: str | None) -> tuple[str, int]:
    wide = bool(aircraft and any(x in aircraft for x in ("787", "777", "A350", "A330")))
    return ("wide", 34) if wide else ("narrow", 30)


def seat_price(row: int, letter: str, groups: tuple[str, ...], rows: int) -> tuple[str, int]:
    """Return (seat type, price in minor units)."""
    window = {groups[0][0], groups[-1][-1]}
    aisle = set()
    for i, g in enumerate(groups):
        if i > 0:
            aisle.add(g[0])
        if i < len(groups) - 1:
            aisle.add(g[-1])
    exit_rows = (12, 13) if rows <= 30 else (14, 15)
    if row == 1:
        return "front_row", 80000
    if row in exit_rows:
        return "exit_row", 60000
    if row <= 6:
        return "extra_legroom", 45000
    if letter in window:
        return "window", 25000
    if letter in aisle:
        return "aisle", 20000
    return "middle", 0


def seat_map(db: Session, journey_id: int, segment: FlightSegment) -> dict:
    layout, rows = _layout(segment.aircraft)
    groups = LAYOUTS[layout]
    rng = random.Random(int(hashlib.sha256(f"{journey_id}:{segment.position}".encode()).hexdigest()[:12], 16))
    taken = {s for (s,) in db.execute(select(SeatAssignment.seat).where(
        SeatAssignment.journey_id == journey_id, SeatAssignment.segment_position == segment.position))}
    seats = []
    for row in range(1, rows + 1):
        for letter in "".join(groups):
            stype, price = seat_price(row, letter, groups, rows)
            state = "occupied" if rng.random() < 0.38 else "available"
            if f"{row}{letter}" in taken:
                state = "occupied"
            seats.append({"seat": f"{row}{letter}", "row": row, "letter": letter, "type": stype, "price": price, "state": state,
                          "restricted": stype == "exit_row"})
    return {
        "journey_id": journey_id, "segment_position": segment.position, "flight_number": segment.flight_number,
        "aircraft": segment.aircraft, "groups": list(groups), "rows": rows, "seats": seats, "is_simulated": True,
        "notes": ["Exit-row seats are not available to passengers under 15, passengers needing assistance, or those travelling with infants."],
    }


ADDONS = [
    {"code": "bag_5", "category": "baggage", "label": "Extra baggage, 5 kg", "price": 100000, "refundable": True, "per_passenger": True},
    {"code": "bag_10", "category": "baggage", "label": "Extra baggage, 10 kg", "price": 190000, "refundable": True, "per_passenger": True},
    {"code": "bag_15", "category": "baggage", "label": "Extra baggage, 15 kg", "price": 270000, "refundable": True, "per_passenger": True},
    {"code": "meal_veg", "category": "meals", "label": "Vegetarian meal", "price": 35000, "refundable": False, "per_passenger": True},
    {"code": "meal_nonveg", "category": "meals", "label": "Non-vegetarian meal", "price": 40000, "refundable": False, "per_passenger": True},
    {"code": "meal_vegan", "category": "meals", "label": "Vegan meal", "price": 40000, "refundable": False, "per_passenger": True},
    {"code": "assist_wheelchair", "category": "assistance", "label": "Wheelchair assistance", "price": 0, "refundable": True, "per_passenger": True},
    {"code": "priority_boarding", "category": "convenience", "label": "Priority boarding", "price": 30000, "refundable": False, "per_passenger": True},
    {"code": "fast_track", "category": "convenience", "label": "Fast-track security", "price": 50000, "refundable": False, "per_passenger": True},
    {"code": "wifi", "category": "convenience", "label": "In-flight Wi-Fi", "price": 45000, "refundable": False, "per_passenger": True},
    {"code": "insurance", "category": "travel_extras", "label": "Travel insurance (partner, simulated)", "price": 59900, "refundable": False, "per_passenger": True},
    {"code": "transfer", "category": "travel_extras", "label": "Airport transfer (partner, simulated)", "price": 150000, "refundable": True, "per_passenger": False},
]
ADDON_INDEX = {a["code"]: a for a in ADDONS}


def release_expired_holds(db: Session) -> int:
    """Release seats and expire bookings whose payment window has passed."""
    expired = db.scalars(select(Booking).where(
        Booking.status == "pending", Booking.hold_expires_at.is_not(None), Booking.hold_expires_at < now())).all()
    for b in expired:
        if ensure_utc(b.hold_expires_at) and ensure_utc(b.hold_expires_at) < now():
            db.execute(delete(SeatAssignment).where(SeatAssignment.booking_id == b.id))
            b.status, b.payment_status = "failed", "failed"
    db.commit()
    return len(expired)


def new_hold_deadline():
    return now() + timedelta(minutes=get_settings().seat_hold_minutes)
