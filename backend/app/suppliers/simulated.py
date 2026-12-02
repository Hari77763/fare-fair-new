"""Simulated suppliers for development, demos and tests.

Every result from this module is flagged is_simulated and is labelled as such throughout the API and UI.
Schedules are deterministic per route and date, so several suppliers return the same journeys at different
prices, which is exactly what the deduplication and ranking engines need to handle."""
import asyncio
import base64
import hashlib
import json
import random
import time
from datetime import UTC, date, datetime, timedelta

from app import reference as ref
from app.core.config import get_settings
from app.suppliers.base import FlightSupplier, OfferDTO, SearchQuery, SegmentDTO, VerifyResult

LOW_COST = {"6E", "SG", "QP", "IX"}
CARRIER_HUB = {
    "EK": "DXB", "QR": "DOH", "EY": "AUH", "TK": "IST", "SQ": "SIN", "TG": "BKK",
    "MH": "KUL", "CX": "HKG", "LH": "FRA", "AF": "CDG", "KL": "AMS", "UL": "CMB",
}
HOME_COUNTRY = {"BA": "GB", "JL": "JP", "QF": "AU"}
INDIAN = {"6E", "AI", "QP", "SG", "IX"}
DIRECT_RANGE = {"AI": 12500, "6E": 6500, "IX": 4500, "SG": 4500, "QP": 4500}
REGION_CARRIERS = {
    "AE": ["EK", "EY", "6E", "AI", "IX"], "QA": ["QR", "6E", "AI"], "GB": ["BA", "AI", "EK", "QR", "TK", "6E"],
    "SG": ["SQ", "AI", "6E", "EK"], "TH": ["TG", "6E", "AI", "SQ"], "MY": ["MH", "6E", "AI", "SQ"],
    "HK": ["CX", "AI", "SQ"], "JP": ["JL", "AI", "SQ"], "US": ["AI", "EK", "QR", "LH"], "DE": ["LH", "AI", "EK", "QR"],
    "FR": ["AF", "AI", "EK", "QR"], "NL": ["KL", "AI", "EK", "QR"], "AU": ["QF", "SQ", "AI", "EK"],
    "MV": ["6E", "AI", "UL"], "LK": ["UL", "6E", "AI"], "NP": ["AI", "6E"], "ID": ["SQ", "AI", "EK"],
    "TR": ["TK", "6E", "AI"],
}
CABIN_MULT = {"economy": 1.0, "premium_economy": 1.6, "business": 3.3, "first": 5.5}


def _rng(*parts) -> random.Random:
    digest = hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()
    return random.Random(int(digest[:16], 16))


def _aircraft(distance: float, rng: random.Random) -> str:
    if distance < 1000:
        return rng.choice(["Airbus A320neo", "Boeing 737-800", "ATR 72-600"])
    if distance < 3500:
        return rng.choice(["Airbus A320neo", "Airbus A321neo", "Boeing 737 MAX 8"])
    return rng.choice(["Boeing 787-9", "Airbus A350-900", "Boeing 777-300ER", "Airbus A330-300"])


def _carriers_for(origin: str, dest: str) -> list[str]:
    if ref.is_domestic(origin, dest):
        return ["6E", "AI", "QP", "SG", "IX"]
    foreign = dest if ref.airport(origin)["country"] == "IN" else origin
    return REGION_CARRIERS.get(ref.airport(foreign)["country"], ["AI", "EK", "QR"])


def _path_for(carrier: str, origin: str, dest: str, rng: random.Random) -> list[str] | None:
    """Return the airport path [o, d] or [o, hub, d], or None if this carrier would not fly it."""
    d = ref.distance_km(origin, dest)
    if carrier in CARRIER_HUB:
        hub = CARRIER_HUB[carrier]
        if hub in (origin, dest):
            return [origin, dest]
        detour = (ref.distance_km(origin, hub) + ref.distance_km(hub, dest)) / d
        return [origin, hub, dest] if detour < 2.2 else None
    if carrier in HOME_COUNTRY:
        home = HOME_COUNTRY[carrier]
        if home in (ref.airport(origin)["country"], ref.airport(dest)["country"]):
            return [origin, dest]
        return None
    if carrier in INDIAN:
        if d <= DIRECT_RANGE.get(carrier, 4500) and rng.random() < 0.8:
            return [origin, dest]
        hubs = [h for h in ("DEL", "BOM", "BLR", "HYD") if h not in (origin, dest)]
        hubs = [h for h in hubs if (ref.distance_km(origin, h) + ref.distance_km(h, dest)) / d < 1.7]
        if hubs:
            return [origin, rng.choice(hubs), dest]
        return [origin, dest] if d <= DIRECT_RANGE.get(carrier, 4500) else None
    return [origin, dest]


def build_itineraries(origin: str, dest: str, on: date) -> list[dict]:
    """Deterministic list of itineraries (segments + pre-supplier price per adult, minor units)."""
    rng = _rng("schedule", origin, dest, on.isoformat())
    domestic = ref.is_domestic(origin, dest)
    total_d = ref.distance_km(origin, dest)
    carriers = _carriers_for(origin, dest)
    out: list[dict] = []
    wanted = rng.randint(5, 8)
    attempts = 0
    while len(out) < wanted and attempts < 40:
        attempts += 1
        carrier = rng.choice(carriers)
        path = _path_for(carrier, origin, dest, rng)
        if not path:
            continue
        dep_hour = rng.choice([5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 18, 19, 20, 21, 22, 23]) + rng.choice([0, 0.25, 0.5, 0.75])
        local = datetime(on.year, on.month, on.day) + timedelta(hours=dep_hour)
        dep_utc = ref.local_to_utc(path[0], local)
        segments: list[SegmentDTO] = []
        cursor = dep_utc
        for i in range(len(path) - 1):
            a, b = path[i], path[i + 1]
            dist = ref.distance_km(a, b)
            minutes = round(dist / 780 * 60 + 35)
            seg = SegmentDTO(
                origin=a, destination=b, departure_utc=cursor, arrival_utc=cursor + timedelta(minutes=minutes),
                marketing_carrier=carrier, operating_carrier=carrier,
                flight_number=f"{carrier}{rng.randint(101, 989)}", aircraft=_aircraft(dist, rng),
                origin_terminal=f"T{rng.randint(1, 3)}", destination_terminal=f"T{rng.randint(1, 3)}",
            )
            segments.append(seg)
            cursor = seg.arrival_utc + timedelta(minutes=rng.randint(75, 200) if domestic else rng.randint(95, 290))
        if any(o["segments"][0].flight_number == segments[0].flight_number for o in out):
            continue
        # price per adult (INR), before supplier adjustments
        base = (1700 + total_d * 2.1) if domestic else (7500 + total_d * 3.3)
        tier = 0.82 if carrier in LOW_COST else (1.12 if carrier in CARRIER_HUB or carrier in HOME_COUNTRY else 1.0)
        days = (on - datetime.now(UTC).date()).days
        urgency = 1.0 + max(0.0, (21 - max(days, 0)) / 21) * 0.55
        weekday = {4: 1.08, 6: 1.08, 1: 0.93, 2: 0.93}.get(on.weekday(), 1.0)
        stops_factor = 0.9 if len(path) > 2 else 1.0
        base *= tier * urgency * weekday * stops_factor * rng.uniform(0.9, 1.15)
        out.append({"index": len(out), "carrier": carrier, "segments": segments, "base_inr": base, "domestic": domestic})
    return out


# fare families: name -> (price multiplier, extra bag kg, refundable, cancel fee INR (dom, intl), change fee INR (dom, intl))
FAMILIES = {
    "Saver": (1.0, 0, False, None, (750, 2500)),
    "Flex": (1.18, 5, True, (1500, 4000), (0, 0)),
    "Light": (0.93, -99, False, None, None),  # no checked bag, not changeable
}


class SimulatedSupplier(FlightSupplier):
    is_simulated = True

    def __init__(self, key, name, supplier_type, *, markup=0.0, fee_inr=0, payment_inr=0, families=("Saver",),
                 coverage=1.0, latency=(0.2, 0.7), fail_rate=0.0, slow_rate=0.0, drift_rate=0.05,
                 unavailable_rate=0.02, seller_is_carrier=False, cache_ttl=300):
        super().__init__()
        self.key, self.name, self.supplier_type = key, name, supplier_type
        self.markup, self.fee_inr, self.payment_inr = markup, fee_inr, payment_inr
        self.families, self.coverage, self.latency = families, coverage, latency
        self.fail_rate, self.slow_rate = fail_rate, slow_rate
        self.drift_rate, self.unavailable_rate = drift_rate, unavailable_rate
        self.seller_is_carrier = seller_is_carrier
        self.cache_ttl_seconds = cache_ttl

    def get_capabilities(self):
        return {"search": True, "verify_price": True, "booking": True, "redirect": False, "simulated": True}

    async def search(self, query: SearchQuery) -> list[OfferDTO]:
        timeout = get_settings().supplier_timeout_seconds
        if self.fail_rate and random.random() < self.fail_rate:
            await asyncio.sleep(0.1)
            raise RuntimeError("Simulated upstream error")
        if self.slow_rate and random.random() < self.slow_rate:
            await asyncio.sleep(timeout * 1.6)  # exceeds the orchestrator timeout on purpose
        await asyncio.sleep(random.uniform(*self.latency))
        return self.normalize(build_itineraries(query.origin, query.destination, query.departure_date), query)

    def normalize(self, raw: list[dict], query: SearchQuery) -> list[OfferDTO]:
        offers: list[OfferDTO] = []
        for itin in raw:
            rng = _rng("cover", self.key, itin["segments"][0].flight_number, query.departure_date)
            if rng.random() > self.coverage:
                continue
            for family in self.families:
                offer = self._price(itin, family, query)
                if offer:
                    offers.append(offer)
        return offers

    def _price(self, itin: dict, family: str, q: SearchQuery) -> OfferDTO | None:
        mult, extra_bag, refundable, cancel, change = FAMILIES[family]
        domestic = itin["domestic"]
        carrier = itin["carrier"]
        base_adult = itin["base_inr"] * CABIN_MULT.get(q.cabin, 1.0) * mult
        jitter = _rng("jit", self.key, itin["segments"][0].flight_number, q.departure_date).uniform(0.985, 1.02)
        base_adult *= (1 + self.markup) * jitter
        pax_factor = q.adults + q.children * 0.9 + q.infants * 0.1
        base = round(base_adult * pax_factor) * 100
        taxes = round((base_adult * 0.15 + (350 if domestic else 1800)) * pax_factor) * 100
        bag = (15 if domestic else 23) if carrier not in LOW_COST or domestic else 20
        bag = max(0, bag + extra_bag)
        if family == "Light" and domestic:
            bag = 0
        elif family == "Light":
            bag = 15
        idx = 0 if domestic else 1
        seller = ref.airlines()[carrier]["name"] if self.seller_is_carrier else self.name
        payload = {"s": self.key, "o": q.origin, "d": q.destination, "dt": q.departure_date.isoformat(),
                   "i": itin["index"], "f": family, "c": q.cabin, "a": q.adults, "ch": q.children, "in": q.infants}
        ref_token = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode()
        return OfferDTO(
            supplier_key=self.key, seller_name=seller, seller_type=self.supplier_type,
            segments=itin["segments"], cabin=q.cabin, fare_family=family,
            checked_bag_kg=bag, cabin_bag_kg=7, refundable=refundable,
            cancellation_fee_minor=(cancel[idx] * 100 * q.passengers if cancel else None),
            change_fee_minor=(None if change is None else change[idx] * 100 * q.passengers),
            base_fare=base, taxes=taxes, supplier_fee=self.fee_inr * 100 * q.passengers,
            payment_fee=self.payment_inr * 100, currency="INR",
            booking_url=None, supplier_ref=ref_token,
            meals_included=(carrier not in LOW_COST and not domestic),
            seat_selection_included=(family == "Flex"),
        )

    async def verify_price(self, offer_ref: str, expected_total: int) -> VerifyResult:
        await asyncio.sleep(random.uniform(0.05, 0.2))
        try:
            p = json.loads(base64.urlsafe_b64decode(offer_ref.encode()))
            q = SearchQuery(p["o"], p["d"], date.fromisoformat(p["dt"]), p["a"], p["ch"], p["in"], p["c"])
        except Exception:
            return VerifyResult("unavailable", message="Unrecognised offer reference.")
        itins = build_itineraries(q.origin, q.destination, q.departure_date)
        itin = next((i for i in itins if i["index"] == p["i"]), None)
        if not itin:
            return VerifyResult("unavailable", message="Flight no longer operates on this date.")
        current = self._price(itin, p["f"], q)
        if not current:
            return VerifyResult("unavailable", message="Fare no longer offered.")
        bucket = int(time.time() // 600)
        r = _rng("verify", offer_ref, bucket)
        roll = r.random()
        if get_settings().simulated_drift_scale == 0:
            roll = 1.0
        if roll < self.unavailable_rate:
            return VerifyResult("unavailable", message="The seller could not confirm this fare or seat.")
        scale = 1.0
        if roll < self.unavailable_rate + self.drift_rate:
            scale = 1 + r.choice([-1, 1]) * r.uniform(0.01, 0.04)
        total = round(current.total_price * scale)
        return VerifyResult(
            "verified", total_price=total, base_fare=round(current.base_fare * scale), taxes=round(current.taxes * scale),
            message="Price confirmed by the seller." if scale == 1 else "The seller confirmed a different price.",
        )


def build_simulated_suppliers() -> list[SimulatedSupplier]:
    return [
        SimulatedSupplier("sim_airline_direct", "Airline direct (simulated)", "airline_direct", markup=0.0,
                          families=("Saver", "Flex"), latency=(0.2, 0.6), seller_is_carrier=True, cache_ttl=300),
        SimulatedSupplier("sim_ota_one", "Demo OTA One", "ota", markup=-0.025, fee_inr=149, families=("Saver", "Flex"),
                          coverage=0.9, latency=(0.3, 0.9), cache_ttl=300),
        SimulatedSupplier("sim_ota_two", "Demo OTA Two", "ota", markup=-0.045, fee_inr=99, payment_inr=60,
                          families=("Saver",), coverage=0.85, latency=(0.4, 1.1), drift_rate=0.25,
                          unavailable_rate=0.08, cache_ttl=300),
        SimulatedSupplier("sim_consolidator", "Demo Consolidator", "consolidator", markup=-0.06,
                          families=("Light", "Saver"), coverage=0.75, latency=(0.5, 1.3), cache_ttl=600),
        SimulatedSupplier("sim_flaky", "Demo Flaky Travel", "ota", markup=-0.08, fee_inr=0, families=("Saver",),
                          coverage=0.8, latency=(0.2, 0.5), fail_rate=0.2, slow_rate=0.25, cache_ttl=120),
    ]
