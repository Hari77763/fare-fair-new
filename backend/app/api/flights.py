import json
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.db import get_db
from app.core.security import optional_user, rate_limit
from app.models import FareProduct, SearchRequest, SupplierOffer
from app.ranking import Filters, build_results
from app.schemas.search import FilterParams, SearchIn
from app.search.combos import find_combinations
from app.search.service import flexible_dates, load_search_offers, run_search, search_events
from app.services.bookings import load_offers
from app.verification import verify_offer

router = APIRouter(tags=["flights"])
settings = get_settings()


@router.post("/search")
async def search(p: SearchIn, request: Request, db: Session = Depends(get_db), user=Depends(optional_user)):
    rate_limit(request, settings.search_rate_limit_per_minute, "search")
    return await run_search(db, p, user.id if user else None)


@router.get("/search/stream")
async def search_stream(request: Request, origin: str, destination: str, departure_date: date, adults: int = 1, children: int = 0,
                        infants: int = 0, cabin: str = "economy", include_nearby: bool = False, filters: str | None = None,
                        db: Session = Depends(get_db), user=Depends(optional_user)):
    """Server-sent events. Suppliers' results are streamed as they respond; slow suppliers never block the rest."""
    rate_limit(request, settings.search_rate_limit_per_minute, "search")
    try:
        p = SearchIn(origin=origin, destination=destination, departure_date=departure_date, adults=adults, children=children,
                     infants=infants, cabin=cabin, include_nearby=include_nearby,
                     filters=FilterParams(**json.loads(filters)) if filters else FilterParams())
    except Exception as exc:
        raise HTTPException(422, str(exc)) from exc

    async def gen():
        async for ev in search_events(db, p, user.id if user else None):
            yield f"event: {ev['event']}\ndata: {json.dumps(ev, default=str)}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/search/flex")
async def search_flex(request: Request, origin: str, destination: str, departure_date: date, adults: int = 1, children: int = 0,
                      infants: int = 0, cabin: str = "economy", span: int = Query(3, ge=1, le=7), db: Session = Depends(get_db)):
    rate_limit(request, settings.search_rate_limit_per_minute, "search")
    p = SearchIn(origin=origin, destination=destination, departure_date=departure_date, adults=adults, children=children,
                 infants=infants, cabin=cabin)
    days = await flexible_dates(db, p, span)
    priced = [d for d in days if d["min_price"] is not None]
    cheapest = min(priced, key=lambda d: d["min_price"]) if priced else None
    return {"days": days, "cheapest_date": cheapest["date"] if cheapest else None}


@router.get("/search/sites")
def compare_sites(origin: str, destination: str, departure_date: date, adults: int = Query(1, ge=1, le=9), children: int = Query(0, ge=0, le=8),
                  infants: int = Query(0, ge=0, le=4), cabin: str = "economy"):
    """Pre-filled search links to other flight sites (no prices, no scraping)."""
    from app.search.deeplinks import sites

    SearchIn(origin=origin, destination=destination, departure_date=departure_date, adults=adults, children=children, infants=infants, cabin=cabin)
    return {"sites": sites(origin, destination, departure_date, adults, children, infants, cabin),
            "note": "These links open each site's own search for your trip. FareFair does not show or control their prices."}


@router.get("/search/calendar")
async def fare_calendar(request: Request, origin: str, destination: str, month: str, adults: int = Query(1, ge=1, le=9), cabin: str = "economy",
                        db: Session = Depends(get_db)):
    """Lowest total per day for a month (YYYY-MM), for a colour-coded fare calendar. Uses the same supplier searches as normal
    search, so each day carries the same freshness rules; days with no offers are returned with null."""
    rate_limit(request, 6, "calendar")
    try:
        first = date.fromisoformat(month + "-01")
    except ValueError as exc:
        raise HTTPException(422, "month must be YYYY-MM") from exc
    from calendar import monthrange
    from datetime import timedelta

    from app.core.timeutil import now
    from app.search.service import quick_prices
    from app.suppliers.base import SearchQuery

    SearchIn(origin=origin, destination=destination, departure_date=max(first, now().date()), adults=adults, cabin=cabin)  # validates inputs
    today = now().date()
    days = [first + timedelta(days=i) for i in range(monthrange(first.year, first.month)[1])]
    days = [d for d in days if today <= d <= today + timedelta(days=330)]
    import asyncio

    sem = asyncio.Semaphore(6)

    async def one(d):
        async with sem:
            low, count, outcomes = await quick_prices(db, SearchQuery(origin.upper(), destination.upper(), d, adults, 0, 0, cabin))
            return {"date": d.isoformat(), "min_price": low, "offers": count, "is_simulated": any(o.is_simulated for o in outcomes if o.offers)}

    out = await asyncio.gather(*(one(d) for d in days))
    priced = [d["min_price"] for d in out if d["min_price"]]
    return {"month": month, "origin": origin.upper(), "destination": destination.upper(), "days": out,
            "stats": {"min": min(priced) if priced else None, "max": max(priced) if priced else None,
                      "cheapest_date": min((d for d in out if d["min_price"]), key=lambda d: d["min_price"])["date"] if priced else None},
            "note": "Lowest fare found per day at the time of this request. Prices change; verify before booking."}


@router.get("/search/combinations")
async def combinations(request: Request, origin: str, destination: str, departure_date: date, adults: int = 1, cabin: str = "economy",
                       db: Session = Depends(get_db)):
    rate_limit(request, 10, "combos")
    p = SearchIn(origin=origin, destination=destination, departure_date=departure_date, adults=adults, cabin=cabin)
    base = await run_search(db, p)
    best = base["rankings"]["absolute_cheapest"]["total"] if base["rankings"]["absolute_cheapest"] else None
    return {"combinations": await find_combinations(db, p, best), "protected_best_total": best,
            "notice": "Self-transfer itineraries are separate tickets and carry extra risk. Compare carefully."}


@router.get("/search/{search_id}")
def search_results(search_id: int, filters: Annotated[FilterParams, Query()], db: Session = Depends(get_db)):
    """Re-filter or re-sort a previous search without calling suppliers again."""
    sr = db.get(SearchRequest, search_id)
    if not sr:
        raise HTTPException(404, "Search not found")
    out = build_results(load_search_offers(db, search_id), filters.to_filters())
    out["search"] = {"id": sr.id, "origin": sr.origin, "destination": sr.destination, "departure_date": sr.departure_date,
                     "adults": sr.adults, "children": sr.children, "infants": sr.infants, "cabin": sr.cabin}
    return out


def _detail(db: Session, offer: SupplierOffer) -> dict:
    siblings = list(db.scalars(select(SupplierOffer).join(FareProduct, FareProduct.id == SupplierOffer.fare_product_id)
                               .where(FareProduct.journey_id == offer.fare_product.journey_id, SupplierOffer.pax_key == offer.pax_key)
                               .options(joinedload(SupplierOffer.fare_product).joinedload(FareProduct.journey), joinedload(SupplierOffer.supplier))).unique())
    group = build_results(siblings, Filters(sort="cheapest"))["journeys"]
    journey = group[0] if group else None
    selected = None
    if journey:
        for fg in journey["fare_products"]:
            for o in fg["offers"]:
                if o["offer_id"] == offer.id:
                    selected = {**o, "fare": {k: v for k, v in fg.items() if k != "offers"}}
    return {
        "offer_id": offer.id, "journey": journey, "selected": selected, "pax_key": offer.pax_key,
        "redirect": {"seller": offer.seller_name, "url": offer.booking_url, "bookable_on_farefair": bool(selected and selected["bookable_on_farefair"]),
                     "message": ("Booked on FareFair as a demonstration; no real ticket is issued." if offer.supplier.is_simulated
                                 else f"You will complete your booking with {offer.seller_name}, who is the seller of this ticket.")},
        "fare_rules": {"cancellation": "Refund rules are set by the airline and seller and are shown before you confirm.",
                       "no_show": "A no-show normally forfeits the fare. Check the seller's terms.",
                       "documents": "Carry valid travel documents and check airline check-in times. This is general guidance, not a substitute for official entry requirements."},
    }


@router.get("/handoff")
def handoff(offer_ids: Annotated[list[int], Query(min_length=1, max_length=6)], adults: int = 1, children: int = 0, infants: int = 0,
            db: Session = Depends(get_db)):
    """What happens when the user continues: which seller(s) they go to and with which pre-filled link. Never auto-redirects."""
    from app.ranking import journey_dict
    from app.search.deeplinks import aviasales_round_trip
    offers = load_offers(db, offer_ids)
    legs = []
    for o in offers:
        j = o.fare_product.journey
        legs.append({"offer_id": o.id, "seller": o.seller_name, "source": o.supplier.name, "simulated": o.supplier.is_simulated,
                     "url": o.booking_url, "origin": j.origin, "destination": j.destination,
                     "departure_date": journey_dict(j)["departure_local"][:10],
                     "price": o.base_fare + o.taxes + o.other_mandatory_fees, "flight": "+".join(s.flight_number for s in j.segments)})
    combined = None
    if (len(offers) == 2 and all(o.supplier.key == "travelpayouts" for o in offers) and children == 0 and infants == 0
            and legs[0]["origin"] == legs[1]["destination"] and legs[0]["destination"] == legs[1]["origin"]
            and legs[0]["departure_date"] and legs[1]["departure_date"]):
        combined = aviasales_round_trip(legs[0]["origin"], legs[0]["destination"], date.fromisoformat(legs[0]["departure_date"]),
                                        date.fromisoformat(legs[1]["departure_date"]), adults, settings.travelpayouts_marker)
    return {"legs": legs, "combined_url": combined, "any_simulated": any(x["simulated"] for x in legs),
            "note": ("These fares come from a price index and may be hours or days old. The seller's page shows the live price, times, "
                     "delays and cancellations. Dates and passengers are pre-filled; you choose the exact flight there. "
                     "Opening the seller's site is your choice: FareFair never redirects you automatically.")}


@router.get("/offers/{offer_id}")
def offer_detail(offer_id: int, db: Session = Depends(get_db)):
    return _detail(db, load_offers(db, [offer_id])[0])


@router.post("/offers/{offer_id}/verify")
async def verify(offer_id: int, request: Request, db: Session = Depends(get_db)):
    rate_limit(request, 30, "verify")
    offer = load_offers(db, [offer_id])[0]
    result = await verify_offer(db, offer)
    return {**result, "detail": _detail(db, offer)}


@router.get("/compare")
def compare(offer_ids: Annotated[list[int], Query(max_length=4)], db: Session = Depends(get_db)):
    return [_detail(db, o) for o in load_offers(db, offer_ids)]
