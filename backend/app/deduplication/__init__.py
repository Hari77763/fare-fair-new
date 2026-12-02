"""Journey and fare-product fingerprinting.

Three things are never merged into one record:
  1. Same journey      - same ordered sequence of flights (journey_fingerprint)
  2. Same fare product - same baggage, cabin and ticket conditions (fare_fingerprint)
  3. Same seller offer - one provider's price and link (a SupplierOffer row)
"""
import hashlib
import json
import re

from app.suppliers.base import OfferDTO, SegmentDTO


def _norm_flight_number(carrier: str, number: str) -> str:
    """6E 204, 6E0204 and 6E204 all become 6E204."""
    digits = re.sub(r"\D", "", number)
    return f"{carrier.upper()}{int(digits) if digits else 0}"


def journey_fingerprint(segments: list[SegmentDTO], cabin: str) -> str:
    canonical = [
        {
            "from": s.origin.upper(),
            "to": s.destination.upper(),
            "departure": s.departure_utc.replace(second=0, microsecond=0).isoformat(),
            "arrival": s.arrival_utc.replace(second=0, microsecond=0).isoformat(),
            "operating_carrier": s.operating_carrier.upper(),
            "flight_number": _norm_flight_number(s.marketing_carrier, s.flight_number),
        }
        for s in segments
    ]
    payload = json.dumps({"segments": canonical, "cabin": cabin}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def fare_fingerprint(journey_fp: str, offer: OfferDTO) -> str:
    """A basic fare without checked baggage must never equal a flexible fare with baggage."""
    payload = json.dumps(
        {
            "journey": journey_fp,
            "family": re.sub(r"[^a-z0-9]", "", offer.fare_family.lower()),
            "checked": offer.checked_bag_kg,
            "cabin_bag": offer.cabin_bag_kg,
            "refundable": offer.refundable,
            "changeable": offer.change_fee_minor is not None,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode()).hexdigest()
