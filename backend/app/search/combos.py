"""Smart flight combinations: separate-ticket (self-transfer) itineraries through a connecting airport.
Always labelled self-transfer: separate tickets, baggage is not transferred and a missed connection is not protected."""
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app import reference as ref
from app.ranking import Filters
from app.schemas.search import SearchIn
from app.search.service import run_search

MIN_LAYOVER = timedelta(hours=3)
MAX_LAYOVER = timedelta(hours=14)
HUBS = ["DEL", "BOM", "DXB", "DOH", "SIN"]


def _cheapest(result: dict):
    best = None
    for j in result.get("journeys", []):
        for fg in j["fare_products"]:
            for o in fg["offers"]:
                if best is None or o["price"]["total"] < best[1]["price"]["total"]:
                    best = (j, o)
    return best


async def find_combinations(db: Session, p: SearchIn, protected_best: int | None, max_hubs: int = 3) -> list[dict]:
    d = ref.distance_km(p.origin, p.destination)
    hubs = [h for h in HUBS if h not in (p.origin, p.destination)
            and (ref.distance_km(p.origin, h) + ref.distance_km(h, p.destination)) / d < 1.45][:max_hubs]
    combos: list[dict] = []
    for hub in hubs:
        base = p.model_copy(update={"origin": hub, "destination": p.destination, "filters": p.filters.model_copy(update={"sort": "cheapest"})})
        first = p.model_copy(update={"origin": p.origin, "destination": hub, "filters": p.filters.model_copy(update={"sort": "cheapest"})})
        r1 = await run_search(db, first)
        c1 = _cheapest(r1)
        if not c1:
            continue
        arr1 = datetime.fromisoformat(c1[0]["arrival_local"])
        for day in (0, 1):
            second = base.model_copy(update={"departure_date": p.departure_date + timedelta(days=day)})
            r2 = await run_search(db, second)
            best = None
            for j in r2["journeys"]:
                dep2 = datetime.fromisoformat(j["departure_local"])
                gap = dep2.replace(tzinfo=None) - arr1.replace(tzinfo=None)  # same-airport local times
                if not (MIN_LAYOVER <= gap <= MAX_LAYOVER):
                    continue
                for fg in j["fare_products"]:
                    for o in fg["offers"]:
                        if best is None or o["price"]["total"] < best[1]["price"]["total"]:
                            best = (j, o, gap)
            if best:
                total = c1[1]["price"]["total"] + best[1]["price"]["total"]
                combos.append({
                    "hub": hub, "hub_city": ref.airport(hub)["city"], "total": total, "currency": "INR",
                    "layover_minutes": int(best[2].total_seconds() // 60),
                    "legs": [{"journey": c1[0], "offer": c1[1]}, {"journey": best[0], "offer": best[1]}],
                    "saving_vs_protected": (protected_best - total) if protected_best else None,
                    "journey_type": "self_transfer",
                    "warnings": [
                        "Self-transfer: you hold two separate tickets.",
                        "You must collect and re-check baggage yourself.",
                        "If the first flight is late and you miss the second, the airline is not obliged to rebook you.",
                        "Check visa and transit requirements for the connecting airport.",
                    ],
                })
                break
    combos.sort(key=lambda c: c["total"])
    return combos[:3]
