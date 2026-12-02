"""Search orchestration: concurrent supplier calls, per-supplier timeouts, circuit breakers, supplier-specific
caching, partial results as suppliers answer, and persistence into journeys / fare products / offers."""
import asyncio
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from app import reference as ref
from app.core.cache import cache_get, cache_set
from app.core.config import get_settings
from app.core.timeutil import now
from app.deduplication import fare_fingerprint, journey_fingerprint
from app.models import (
    FareProduct,
    FlightSegment,
    Journey,
    PriceHistory,
    SearchOffer,
    SearchRequest,
    SearchSupplierResult,
    Supplier,
    SupplierApiLog,
    SupplierOffer,
)
from app.ranking import Filters, build_results
from app.schemas.search import SearchIn
from app.suppliers.base import FlightSupplier, OfferDTO, SearchQuery
from app.suppliers.registry import get_adapters


@dataclass
class SupplierOutcome:
    key: str
    name: str
    status: str  # ok | cache | timeout | error | circuit_open
    offers: list[OfferDTO] = field(default_factory=list)
    latency_ms: int = 0
    error: str | None = None
    is_simulated: bool = False


def expand_queries(p: SearchIn) -> list[SearchQuery]:
    origins = ref.resolve_city_codes(p.origin)
    dests = ref.resolve_city_codes(p.destination)
    if p.include_nearby:
        origins = list(dict.fromkeys(origins + [n for o in origins for n in ref.airport(o)["nearby"]][:2]))
        dests = list(dict.fromkeys(dests + [n for d in dests for n in ref.airport(d)["nearby"]][:2]))
    return [
        SearchQuery(o, d, p.departure_date, p.adults, p.children, p.infants, p.cabin, p.currency)
        for o in origins for d in dests if o != d
    ]


async def call_supplier(adapter: FlightSupplier, queries: list[SearchQuery]) -> SupplierOutcome:
    settings = get_settings()
    start = time.monotonic()
    base = SupplierOutcome(adapter.key, adapter.name, "ok", is_simulated=adapter.is_simulated)
    if adapter.breaker.is_open:
        base.status = "circuit_open"
        return base

    async def one(q: SearchQuery):
        key = f"search:{adapter.key}:{q.cache_key()}"
        if adapter.cache_ttl_seconds > 0:
            hit = cache_get(key)
            if hit is not None:
                return [OfferDTO.from_dict(d) for d in hit], True
        found = await adapter.search(q)
        if adapter.cache_ttl_seconds > 0:
            cache_set(key, [o.to_dict() for o in found], adapter.cache_ttl_seconds)
        return found, False

    try:
        results = await asyncio.wait_for(asyncio.gather(*(one(q) for q in queries)), settings.supplier_timeout_seconds)
        base.offers = [o for offers, _ in results for o in offers]
        base.status = "cache" if all(c for _, c in results) else "ok"
        adapter.breaker.record_success()
    except asyncio.TimeoutError:
        base.status = "timeout"
        adapter.breaker.record_failure()
    except Exception as exc:  # one broken supplier must never break the search
        base.status, base.error = "error", str(exc)[:250]
        adapter.breaker.record_failure()
    base.latency_ms = int((time.monotonic() - start) * 1000)
    return base


async def run_adapters(adapters: list[FlightSupplier], queries: list[SearchQuery]) -> AsyncIterator[SupplierOutcome]:
    """Yield each supplier's outcome as soon as it arrives."""
    pending = {asyncio.create_task(call_supplier(a, queries)) for a in adapters}
    while pending:
        done, pending = await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
        for t in done:
            yield t.result()


def active_adapters(db: Session) -> tuple[list[FlightSupplier], dict[str, Supplier]]:
    rows = {s.key: s for s in db.scalars(select(Supplier).where(Supplier.enabled.is_(True)))}
    return [a for k, a in get_adapters().items() if k in rows], rows


def persist_outcome(db: Session, outcome: SupplierOutcome, supplier: Supplier, search_id: int, pax_key: str = "1-0-0") -> None:
    journeys: dict[str, Journey] = {}
    fares: dict[str, FareProduct] = {}
    for dto in outcome.offers:
        jfp = journey_fingerprint(dto.segments, dto.cabin)
        journey = journeys.get(jfp) or db.scalar(select(Journey).where(Journey.fingerprint == jfp))
        if not journey:
            first, last = dto.segments[0], dto.segments[-1]
            journey = Journey(
                fingerprint=jfp, origin=first.origin, destination=last.destination, departure_utc=first.departure_utc,
                arrival_utc=last.arrival_utc, duration_minutes=int((last.arrival_utc - first.departure_utc).total_seconds() // 60),
                stops=len(dto.segments) - 1, cabin=dto.cabin,
                segments=[
                    FlightSegment(position=i, origin=s.origin, destination=s.destination, departure_utc=s.departure_utc,
                                  arrival_utc=s.arrival_utc, marketing_carrier=s.marketing_carrier, operating_carrier=s.operating_carrier,
                                  flight_number=s.flight_number, aircraft=s.aircraft, origin_terminal=s.origin_terminal,
                                  destination_terminal=s.destination_terminal)
                    for i, s in enumerate(dto.segments)
                ],
            )
            db.add(journey)
            db.flush()
        journeys[jfp] = journey
        ffp = fare_fingerprint(jfp, dto)
        fare = fares.get(ffp) or db.scalar(select(FareProduct).where(FareProduct.fingerprint == ffp))
        if not fare:
            fare = FareProduct(
                journey_id=journey.id, fingerprint=ffp, cabin=dto.cabin, fare_family=dto.fare_family,
                checked_bag_kg=dto.checked_bag_kg, cabin_bag_kg=dto.cabin_bag_kg, refundable=dto.refundable,
                cancellation_fee_minor=dto.cancellation_fee_minor, change_fee_minor=dto.change_fee_minor,
                meals_included=dto.meals_included, seat_selection_included=dto.seat_selection_included,
            )
            db.add(fare)
            db.flush()
        fares[ffp] = fare
        offer = db.scalar(select(SupplierOffer).where(
            SupplierOffer.fare_product_id == fare.id, SupplierOffer.supplier_id == supplier.id,
            SupplierOffer.seller_name == dto.seller_name, SupplierOffer.pax_key == pax_key))
        if offer:
            changed = offer.total_price != dto.total_price
            offer.base_fare, offer.taxes, offer.supplier_fee = dto.base_fare, dto.taxes, dto.supplier_fee
            offer.payment_fee, offer.other_mandatory_fees, offer.total_price = dto.payment_fee, dto.other_mandatory_fees, dto.total_price
            offer.booking_url, offer.supplier_ref, offer.last_checked_at = dto.booking_url, dto.supplier_ref, dto.fetched_at
            if changed or offer.verification_status == "unavailable":
                offer.last_verified_at, offer.verification_status = None, "needs_refresh"
        else:
            offer = SupplierOffer(
                fare_product_id=fare.id, supplier_id=supplier.id, pax_key=pax_key, seller_name=dto.seller_name, seller_type=dto.seller_type,
                currency=dto.currency, base_fare=dto.base_fare, taxes=dto.taxes, supplier_fee=dto.supplier_fee,
                payment_fee=dto.payment_fee, other_mandatory_fees=dto.other_mandatory_fees, total_price=dto.total_price,
                booking_url=dto.booking_url, supplier_ref=dto.supplier_ref, last_checked_at=dto.fetched_at,
                verification_status="needs_refresh",
            )
            db.add(offer)
            db.flush()
        if not db.get(SearchOffer, (search_id, offer.id)):
            db.add(SearchOffer(search_id=search_id, offer_id=offer.id))
        first = dto.segments[0]
        db.add(PriceHistory(route=f"{first.origin}-{dto.segments[-1].destination}", departure_date=first.departure_utc.date().isoformat(),
                            journey_id=journey.id, supplier_id=supplier.id, observed_price=dto.total_price,
                            is_simulated=supplier.is_simulated))
    db.commit()


def load_search_offers(db: Session, search_id: int) -> list[SupplierOffer]:
    stmt = (
        select(SupplierOffer)
        .join(SearchOffer, SearchOffer.offer_id == SupplierOffer.id)
        .where(SearchOffer.search_id == search_id)
        .options(joinedload(SupplierOffer.fare_product).joinedload(FareProduct.journey).selectinload(Journey.segments),
                 joinedload(SupplierOffer.supplier))
    )
    return list(db.scalars(stmt).unique())


def _status_row(o: SupplierOutcome) -> dict:
    return {"key": o.key, "name": o.name, "status": o.status, "result_count": len(o.offers), "latency_ms": o.latency_ms,
            "is_simulated": o.is_simulated, "error": o.error}


async def search_events(db: Session, p: SearchIn, user_id: int | None = None) -> AsyncIterator[dict]:
    """Yields: start, then (supplier, results) after each supplier responds, then done."""
    queries = expand_queries(p)
    adapters, rows = active_adapters(db)
    sr = SearchRequest(user_id=user_id, origin=p.origin, destination=p.destination, departure_date=p.departure_date.isoformat(),
                       adults=p.adults, children=p.children, infants=p.infants, cabin=p.cabin, currency=p.currency)
    db.add(sr)
    db.commit()
    yield {"event": "start", "search_id": sr.id, "suppliers": [{"key": a.key, "name": a.name, "is_simulated": a.is_simulated} for a in adapters],
           "sent_at": now().isoformat()}
    statuses: list[dict] = []
    filters = p.filters.to_filters()
    async for outcome in run_adapters(adapters, queries):
        supplier = rows[outcome.key]
        if outcome.offers:
            persist_outcome(db, outcome, supplier, sr.id, f"{p.adults}-{p.children}-{p.infants}")
        db.add(SupplierApiLog(supplier_id=supplier.id, operation="search", status=outcome.status, latency_ms=outcome.latency_ms,
                              result_count=len(outcome.offers), error=outcome.error))
        db.add(SearchSupplierResult(search_id=sr.id, supplier_id=supplier.id, status=outcome.status,
                                    result_count=len(outcome.offers), latency_ms=outcome.latency_ms, error=outcome.error))
        db.commit()
        row = _status_row(outcome)
        statuses.append(row)
        yield {"event": "supplier", "supplier": row}
        yield {"event": "results", "search_id": sr.id, "suppliers": statuses,
               **build_results(load_search_offers(db, sr.id), filters)}
    yield {"event": "done", "search_id": sr.id, "suppliers": statuses}


async def run_search(db: Session, p: SearchIn, user_id: int | None = None) -> dict:
    last: dict = {}
    start: dict = {}
    async for ev in search_events(db, p, user_id):
        if ev["event"] == "start":
            start = ev
        elif ev["event"] == "results":
            last = ev
    if not last:
        last = {"journeys": [], "rankings": {"absolute_cheapest": None, "cheapest_trusted": None}, "count": 0,
                "suppliers": [], "search_id": start.get("search_id")}
    last.pop("event", None)
    return last


async def quick_prices(db: Session, query: SearchQuery) -> tuple[int | None, int, list[SupplierOutcome]]:
    """Run suppliers without persisting offers. Returns (cheapest total, offer count, outcomes). Used by
    flexible dates, explore and price alerts. Simulated and real results are never mixed up: callers get
    the outcomes so they can see which suppliers were simulated."""
    adapters, _ = active_adapters(db)
    outcomes = [o async for o in run_adapters(adapters, [query])]
    totals = [off.total_price for o in outcomes for off in o.offers]
    return (min(totals) if totals else None), len(totals), outcomes


async def flexible_dates(db: Session, p: SearchIn, span: int = 3) -> list[dict]:
    dates = [p.departure_date + timedelta(days=d) for d in range(-span, span + 1)
             if p.departure_date + timedelta(days=d) >= now().date()]
    results = await asyncio.gather(*(
        quick_prices(db, SearchQuery(p.origin, p.destination, d, p.adults, p.children, p.infants, p.cabin, p.currency))
        for d in dates
    ))
    return [{"date": d.isoformat(), "min_price": r[0], "offers": r[1], "is_selected": d == p.departure_date}
            for d, r in zip(dates, results, strict=True)]
