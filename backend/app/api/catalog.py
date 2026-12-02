from datetime import timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select, cast, Integer
from sqlalchemy.orm import Session

from app import reference as ref
from app.core.config import get_settings
from app.suppliers.registry import get_adapters
from app.core.db import get_db
from app.core.timeutil import now
from app.models import Banner, PriceHistory, Supplier

router = APIRouter(tags=["catalog"])


def _airport_out(a: dict) -> dict:
    return {"iata": a["iata"], "name": a["name"], "city": a["city"], "city_code": a["city_code"], "country": a["country_name"],
            "country_code": a["country"], "nearby": a["nearby"], "tags": a["tags"], "lat": a["lat"], "lon": a["lon"]}


@router.get("/airports")
def search_airports(q: str = Query("", max_length=40), limit: int = 8):
    """Autocomplete by IATA code, city or airport name. City codes such as LON are returned as one entry."""
    needle = q.strip().lower()
    if not needle:
        india = [a for a in ref.airports().values() if a["country"] == "IN"][:limit]
        return [_airport_out(a) for a in india]
    scored: list[tuple[int, dict]] = []
    for a in ref.airports().values():
        iata, city, name, country = a["iata"].lower(), a["city"].lower(), a["name"].lower(), a["country_name"].lower()
        if iata == needle:
            s = 0
        elif city.startswith(needle):
            s = 1
        elif iata.startswith(needle):
            s = 2
        elif name.startswith(needle) or needle in name:
            s = 3
        elif needle in city or country.startswith(needle):
            s = 4
        else:
            continue
        scored.append((s, a))
    scored.sort(key=lambda t: (t[0], t[1]["city"], t[1]["iata"]))
    out = [_airport_out(a) for _, a in scored[:limit]]
    cities = {a["city_code"] for _, a in scored[:limit] if a["city_code"]}
    for code in cities:  # offer "London (all airports)"
        members = [a for a in ref.airports().values() if a["city_code"] == code]
        out.insert(0, {"iata": code, "name": f"{members[0]['city']} (all airports)", "city": members[0]["city"], "city_code": code,
                       "country": members[0]["country_name"], "country_code": members[0]["country"], "nearby": [], "tags": [],
                       "lat": members[0]["lat"], "lon": members[0]["lon"]})
    return out[:limit]


@router.get("/airports/{iata}")
def get_airport(iata: str):
    a = ref.airports().get(iata.upper())
    if not a:
        return {"error": "Unknown airport"}
    return {**_airport_out(a), "timezone": a["timezone"], "nearby_airports": [_airport_out(ref.airport(n)) for n in a["nearby"]]}


POPULAR = [("AMD", "DEL"), ("AMD", "BOM"), ("DEL", "BOM"), ("BOM", "DXB"), ("DEL", "LON"), ("AMD", "LON"), ("DEL", "BLR"), ("BOM", "GOI")]


@router.get("/routes/popular")
def popular_routes(db: Session = Depends(get_db)):
    """Popular routes. 'from_price' is the lowest observed price in the last 30 days and is only included when
    we have observations; simulated observations are flagged."""
    since = now() - timedelta(days=30)
    out = []
    for o, d in POPULAR:
        codes = [x["iata"] for x in ref.airports().values() if x["iata"] == d or x["city_code"] == d]
        route_keys = [f"{o}-{c}" for c in codes]
        row = db.execute(select(func.min(PriceHistory.observed_price), func.max(cast(PriceHistory.is_simulated, Integer)))
                         .where(PriceHistory.route.in_(route_keys), PriceHistory.observed_at > since)).one()
        a, b = ref.airport(o), ref.airport(codes[0])
        out.append({"origin": o, "destination": d, "origin_city": a["city"], "destination_city": b["city"],
                    "domestic": a["country"] == b["country"], "from_price": row[0], "is_simulated": bool(row[1]) if row[0] else False})
    return out


@router.get("/banners")
def banners(db: Session = Depends(get_db)):
    t = now()
    rows = db.scalars(select(Banner).where(Banner.active.is_(True))).all()
    return [{"id": b.id, "title": b.title, "body": b.body, "link": b.link, "kind": b.kind} for b in rows
            if (not b.starts_at or b.starts_at.replace(tzinfo=t.tzinfo) <= t) and (not b.ends_at or b.ends_at.replace(tzinfo=t.tzinfo) >= t)]


@router.get("/currencies")
def currencies():
    """Indicative display rates only. Prices are charged in INR; rates are not live and must be replaced by a licensed FX feed."""
    return {"base": "INR", "indicative": True,
            "note": "Indicative rates for display only. You are charged in INR.",
            "rates": {"INR": 1.0, "USD": 0.012, "EUR": 0.011, "GBP": 0.0095, "AED": 0.044}}


@router.get("/meta")
def meta(db: Session = Depends(get_db)):
    s = get_settings()
    suppliers = db.scalars(select(Supplier).where(Supplier.enabled.is_(True))).all()
    return {"app": s.app_name, "environment": s.environment, "payments_mode": s.payments_mode,
            "simulated_data": any(x.is_simulated for x in suppliers),
            "live_suppliers": [x.name for x in suppliers if not x.is_simulated and x.key in get_adapters()],
            "suppliers": [{"key": x.key, "name": x.name, "is_simulated": x.is_simulated, "type": x.supplier_type} for x in suppliers],
            "farefair_fee": 0}
