"""Turns persisted offers into comparable journey groups, filters, sorts and the two price rankings:

  absolute cheapest  - lowest total from any eligible seller (price-first)
  cheapest trusted   - lowest total from a seller that meets the trust requirements

Suppliers cannot pay to move up. Ranking uses total price and journey data only."""
from collections import defaultdict
from dataclasses import dataclass, field

from app import reference as ref
from app.core.timeutil import ensure_utc, now
from app.models import SupplierOffer
from app.pricing import breakdown, offer_warnings
from app.ranking.trust import trust_state
from app.verification import effective_status


@dataclass
class Filters:
    direct_only: bool = False
    max_stops: int | None = None
    airlines: list[str] = field(default_factory=list)
    dep_from_hour: float | None = None
    dep_to_hour: float | None = None
    arr_from_hour: float | None = None
    arr_to_hour: float | None = None
    max_duration_minutes: int | None = None
    max_layover_minutes: int | None = None
    connecting_airports: list[str] = field(default_factory=list)
    min_checked_bag_kg: int | None = None
    refundable_only: bool = False
    fare_families: list[str] = field(default_factory=list)
    trusted_only: bool = False
    sources: list[str] = field(default_factory=list)  # seller names to show
    verified_only: bool = False
    max_price: int | None = None
    sort: str = "best"  # cheapest | fastest | earliest | latest | best


def _hour(local) -> float:
    return local.hour + local.minute / 60


def offer_dict(o: SupplierOffer, siblings) -> dict:
    trust = trust_state(o.supplier)
    status = effective_status(o)
    checked = ensure_utc(o.last_checked_at)
    return {
        "offer_id": o.id,
        "fare_product_id": o.fare_product_id,
        "seller_name": o.seller_name,
        "seller_type": o.seller_type,
        "supplier_key": o.supplier.key,
        "supplier_name": o.supplier.name,
        "is_simulated": o.supplier.is_simulated,
        "trust": trust,
        "price": breakdown(o),
        "booking_url": o.booking_url,
        "bookable_on_farefair": bool(o.supplier.is_simulated and o.supplier.capabilities.get("booking")),
        "last_checked_at": checked.isoformat() if checked else None,
        "age_seconds": int((now() - checked).total_seconds()) if checked else None,
        "verification_status": status,
        "warnings": offer_warnings(o.fare_product, siblings),
    }


def journey_dict(journey) -> dict:
    segs, prev_arr = [], None
    for s in journey.segments:
        dep_l, arr_l = ref.to_local(s.origin, ensure_utc(s.departure_utc)), ref.to_local(s.destination, ensure_utc(s.arrival_utc))
        layover = int((ensure_utc(s.departure_utc) - prev_arr).total_seconds() // 60) if prev_arr else None
        segs.append({
            "origin": s.origin, "destination": s.destination,
            "origin_name": ref.airports().get(s.origin, {}).get("name"), "destination_name": ref.airports().get(s.destination, {}).get("name"),
            "origin_city": ref.airports().get(s.origin, {}).get("city"), "destination_city": ref.airports().get(s.destination, {}).get("city"),
            "departure_local": dep_l.isoformat(), "arrival_local": arr_l.isoformat(),
            "marketing_carrier": s.marketing_carrier, "operating_carrier": s.operating_carrier,
            "airline_name": ref.airlines().get(s.marketing_carrier, {}).get("name", s.marketing_carrier),
            "flight_number": s.flight_number, "aircraft": s.aircraft,
            "origin_terminal": s.origin_terminal, "destination_terminal": s.destination_terminal,
            "duration_minutes": int((ensure_utc(s.arrival_utc) - ensure_utc(s.departure_utc)).total_seconds() // 60),
            "layover_before_minutes": layover,
            "terminal_change": None,
        })
        prev_arr = ensure_utc(s.arrival_utc)
    for i in range(1, len(segs)):
        a, b = segs[i - 1], segs[i]
        segs[i]["terminal_change"] = bool(a["destination_terminal"] and b["origin_terminal"] and a["destination_terminal"] != b["origin_terminal"])
    dep_l = ref.to_local(journey.origin, ensure_utc(journey.departure_utc))
    arr_l = ref.to_local(journey.destination, ensure_utc(journey.arrival_utc))
    warnings = []
    if journey.journey_type == "self_transfer":
        warnings.append("Self-transfer: separate tickets. Baggage is not transferred and a missed connection is not protected.")
    if any(s["layover_before_minutes"] and s["layover_before_minutes"] < 60 for s in segs):
        warnings.append("Short connection")
    return {
        "journey_id": journey.id, "journey_type": journey.journey_type,
        "origin": journey.origin, "destination": journey.destination,
        "departure_local": dep_l.isoformat(), "arrival_local": arr_l.isoformat(),
        "duration_minutes": journey.duration_minutes, "stops": journey.stops,
        "segments": segs, "carriers": sorted({s["marketing_carrier"] for s in segs}),
        "airline_names": sorted({s["airline_name"] for s in segs}), "warnings": warnings,
    }


def _passes_journey(j: dict, f: Filters) -> bool:
    if f.direct_only and j["stops"] > 0:
        return False
    if f.max_stops is not None and j["stops"] > f.max_stops:
        return False
    if f.airlines and not set(f.airlines) & set(j["carriers"]):
        return False
    dep_h = _hour_from_iso(j["departure_local"])
    arr_h = _hour_from_iso(j["arrival_local"])
    if f.dep_from_hour is not None and dep_h < f.dep_from_hour:
        return False
    if f.dep_to_hour is not None and dep_h > f.dep_to_hour:
        return False
    if f.arr_from_hour is not None and arr_h < f.arr_from_hour:
        return False
    if f.arr_to_hour is not None and arr_h > f.arr_to_hour:
        return False
    if f.max_duration_minutes is not None and j["duration_minutes"] > f.max_duration_minutes:
        return False
    layovers = [s["layover_before_minutes"] for s in j["segments"] if s["layover_before_minutes"]]
    if f.max_layover_minutes is not None and layovers and max(layovers) > f.max_layover_minutes:
        return False
    if f.connecting_airports:
        via = {s["origin"] for s in j["segments"][1:]}
        if j["stops"] > 0 and not via & set(f.connecting_airports):
            return False
    return True


def _hour_from_iso(iso: str) -> float:
    from datetime import datetime

    d = datetime.fromisoformat(iso)
    return d.hour + d.minute / 60


def build_results(offers: list[SupplierOffer], filters: Filters) -> dict:
    by_journey: dict[int, list[SupplierOffer]] = defaultdict(list)
    for o in offers:
        by_journey[o.fare_product.journey_id].append(o)

    groups: list[dict] = []
    for _, offs in by_journey.items():
        journey = offs[0].fare_product.journey
        jd = journey_dict(journey)
        if not _passes_journey(jd, filters):
            continue
        fps = {o.fare_product_id: o.fare_product for o in offs}
        siblings = list(fps.values())
        fare_groups: dict[int, dict] = {}
        for o in offs:
            fp = o.fare_product
            if filters.min_checked_bag_kg is not None and fp.checked_bag_kg < filters.min_checked_bag_kg:
                continue
            if filters.refundable_only and not fp.refundable:
                continue
            if filters.fare_families and fp.fare_family not in filters.fare_families:
                continue
            od = offer_dict(o, siblings)
            if od["verification_status"] == "unavailable":
                continue
            if filters.sources and od["seller_name"] not in filters.sources:
                continue
            if filters.trusted_only and not od["trust"]["trusted"]:
                continue
            if filters.verified_only and od["verification_status"] != "verified":
                continue
            if filters.max_price is not None and od["price"]["total"] > filters.max_price:
                continue
            fg = fare_groups.setdefault(fp.id, {
                "fare_product_id": fp.id, "fare_family": fp.fare_family, "cabin": fp.cabin,
                "checked_bag_kg": fp.checked_bag_kg, "cabin_bag_kg": fp.cabin_bag_kg, "refundable": fp.refundable,
                "cancellation_fee": fp.cancellation_fee_minor, "change_fee": fp.change_fee_minor,
                "changeable": fp.change_fee_minor is not None,
                "meals_included": fp.meals_included, "seat_selection_included": fp.seat_selection_included, "offers": [],
            })
            fg["offers"].append(od)
        if not fare_groups:
            continue
        for fg in fare_groups.values():
            fg["offers"].sort(key=lambda x: x["price"]["total"])
        fgs = sorted(fare_groups.values(), key=lambda g: g["offers"][0]["price"]["total"])
        all_offers = [o for g in fgs for o in g["offers"]]
        cheapest = min(all_offers, key=lambda x: x["price"]["total"])
        trusted = [o for o in all_offers if o["trust"]["trusted"]]
        cheapest_trusted = min(trusted, key=lambda x: x["price"]["total"]) if trusted else None
        jd.update({
            "fare_products": fgs, "offer_count": len(all_offers),
            "min_price": cheapest["price"]["total"], "best_offer_id": cheapest["offer_id"],
            "min_trusted_price": cheapest_trusted["price"]["total"] if cheapest_trusted else None,
            "best_trusted_offer_id": cheapest_trusted["offer_id"] if cheapest_trusted else None,
            "currency": cheapest["price"]["currency"],
        })
        groups.append(jd)

    _sort(groups, filters.sort)
    rankings = {"absolute_cheapest": None, "cheapest_trusted": None}
    if groups:
        flat = [(g, o) for g in groups for fg in g["fare_products"] for o in fg["offers"]]
        g, o = min(flat, key=lambda t: t[1]["price"]["total"])
        rankings["absolute_cheapest"] = _ranking_entry(g, o)
        trusted_flat = [(g, o) for g, o in flat if o["trust"]["trusted"]]
        if trusted_flat:
            g, o = min(trusted_flat, key=lambda t: t[1]["price"]["total"])
            rankings["cheapest_trusted"] = _ranking_entry(g, o)
    return {"journeys": groups, "rankings": rankings, "count": len(groups)}


def _ranking_entry(g: dict, o: dict) -> dict:
    return {
        "journey_id": g["journey_id"], "offer_id": o["offer_id"], "total": o["price"]["total"], "currency": o["price"]["currency"],
        "seller_name": o["seller_name"], "trust_label": o["trust"]["label"], "stops": g["stops"],
        "verification_status": o["verification_status"], "is_simulated": o["is_simulated"],
    }


def _sort(groups: list[dict], mode: str) -> None:
    if not groups:
        return
    if mode == "cheapest":
        groups.sort(key=lambda g: (g["min_price"], g["duration_minutes"]))
    elif mode == "fastest":
        groups.sort(key=lambda g: (g["duration_minutes"], g["min_price"]))
    elif mode == "earliest":
        groups.sort(key=lambda g: g["departure_local"])
    elif mode == "latest":
        groups.sort(key=lambda g: g["departure_local"], reverse=True)
    else:  # best overall: weighted price, duration and stops
        pmin, pmax = min(g["min_price"] for g in groups), max(g["min_price"] for g in groups)
        dmin, dmax = min(g["duration_minutes"] for g in groups), max(g["duration_minutes"] for g in groups)

        def score(g):
            p = (g["min_price"] - pmin) / (pmax - pmin or 1)
            d = (g["duration_minutes"] - dmin) / (dmax - dmin or 1)
            return 0.5 * p + 0.35 * d + 0.15 * min(g["stops"], 2) / 2

        groups.sort(key=score)
