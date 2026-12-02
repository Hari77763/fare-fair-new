"""Fare trends, explore map, AI-style travel planner (rule-based, grounded in current search results), flight tracker."""
import asyncio
import re
import statistics
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import reference as ref
from app.core.config import get_settings
from app.core.db import get_db
from app.core.security import rate_limit
from app.core.timeutil import now
from app.models import PriceHistory
from app.search.service import quick_prices
from app.suppliers.base import SearchQuery

router = APIRouter(tags=["insights"])
settings = get_settings()

DISCLAIMER = ("Statistical estimate from observed prices, not a guarantee. Fares can rise or fall at any time. "
              "Simulated suppliers produce simulated prices.")


def _q(o: str, d: str, day: date, adults: int = 1) -> SearchQuery:
    return SearchQuery(o, d, day, adults, 0, 0, "economy")


def _valid(o: str, d: str) -> tuple[str, str]:
    o, d = o.upper(), d.upper()
    if o not in ref.airports() or d not in ref.airports() or o == d:
        raise HTTPException(400, "Choose two different, valid airports")
    return o, d


@router.get("/insights/trends")
async def trends(request: Request, origin: str, destination: str, departure_date: date, db: Session = Depends(get_db)):
    """Price history for a route plus how the current lowest fare compares with it, and how price varies by departure date."""
    rate_limit(request, 30, "insights")
    o, d = _valid(origin, destination)
    route = f"{o}-{d}"
    rows = db.execute(select(func.date(PriceHistory.observed_at), func.min(PriceHistory.observed_price), func.count())
                      .where(PriceHistory.route == route, PriceHistory.departure_date == departure_date.isoformat())
                      .group_by(func.date(PriceHistory.observed_at)).order_by(func.date(PriceHistory.observed_at))).all()
    history = [{"date": str(r[0]), "min_price": int(r[1]), "samples": int(r[2])} for r in rows]

    current, _, outcomes = await quick_prices(db, _q(o, d, departure_date))
    all_prices = [int(x[0]) for x in db.execute(select(PriceHistory.observed_price).where(PriceHistory.route == route)).all()]

    # price by departure date: sample the next 90 days
    offsets = [3, 7, 14, 21, 30, 45, 60, 90]
    days = [now().date() + timedelta(days=x) for x in offsets]
    sampled = await asyncio.gather(*(quick_prices(db, _q(o, d, day)) for day in days))
    by_date = [{"date": day.isoformat(), "days_ahead": off, "min_price": s[0]} for day, off, s in zip(days, offsets, sampled, strict=True)]

    insight = {"level": "unknown", "message": "Not enough observations on this route to compare yet."}
    if current is not None and len(all_prices) >= 10:
        pct = sum(1 for p in all_prices if p <= current) / len(all_prices)
        med = statistics.median(all_prices)
        level = "low" if pct <= 0.25 else "high" if pct >= 0.75 else "typical"
        insight = {"level": level, "percentile": round(pct * 100), "median": int(med), "samples": len(all_prices),
                   "message": {"low": "Lower than most prices we have seen on this route.",
                               "typical": "In the usual range for this route.",
                               "high": "Higher than most prices we have seen on this route."}[level]}
    priced = [x for x in by_date if x["min_price"]]
    return {"route": route, "departure_date": departure_date.isoformat(), "current_lowest": current, "history": history,
            "by_departure_date": by_date, "cheapest_sampled": min(priced, key=lambda x: x["min_price"]) if priced else None,
            "insight": insight, "is_simulated": any(x.is_simulated for x in outcomes), "disclaimer": DISCLAIMER}


@router.get("/insights/explore")
async def explore(request: Request, origin: str = "AMD", departure_date: date | None = None, tag: str | None = None,
                  max_price: int | None = None, db: Session = Depends(get_db)):
    """Where can I go? Lowest current fare from an origin to each destination, for a map or list."""
    rate_limit(request, 10, "explore")
    o = origin.upper()
    if o not in ref.airports():
        raise HTTPException(400, "Unknown origin airport")
    day = departure_date or (now().date() + timedelta(days=21))
    dests = [a for i, a in ref.airports().items() if i != o and (not tag or tag in a["tags"])][:16]
    results = await asyncio.gather(*(quick_prices(db, _q(o, a["iata"], day)) for a in dests))
    out = []
    for a, r in zip(dests, results, strict=True):
        if r[0] is None or (max_price and r[0] > max_price):
            continue
        out.append({"iata": a["iata"], "city": a["city"], "country": a["country_name"], "lat": a["lat"], "lon": a["lon"],
                    "tags": a["tags"], "lowest_price": r[0], "domestic": ref.is_domestic(o, a["iata"]),
                    "distance_km": round(ref.distance_km(o, a["iata"]))})
    out.sort(key=lambda x: x["lowest_price"])
    return {"origin": {"iata": o, "lat": ref.airport(o)["lat"], "lon": ref.airport(o)["lon"], "city": ref.airport(o)["city"]},
            "departure_date": day.isoformat(), "destinations": out,
            "note": "Lowest total fare found from the suppliers searched at the time of this request. Simulated suppliers produce simulated prices."}


class PlanIn(BaseModel):
    text: str = Field(min_length=3, max_length=400)
    origin: str = "AMD"


MONTHS = {m: i + 1 for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
INTERESTS = {"beach": "beach", "beaches": "beach", "sea": "beach", "mountain": "mountains", "mountains": "mountains", "hills": "mountains",
             "culture": "culture", "heritage": "culture", "history": "culture", "nature": "nature", "shopping": "shopping", "city": "city"}


@router.post("/insights/plan")
async def plan(p: PlanIn, request: Request, db: Session = Depends(get_db)):
    """Travel planner. It reads budget, month and interests from the text with simple rules, then ranks destinations
    by real fares from the current search. It does not invent prices and makes no booking."""
    rate_limit(request, 6, "planner")
    text = p.text.lower()
    o = p.origin.upper()
    if o not in ref.airports():
        raise HTTPException(400, "Unknown origin airport")
    m = re.search(r"(?:under|below|within|budget(?: of)?|upto|up to|less than)\s*(?:rs\.?|inr|₹)?\s*([\d,]+)\s*(k|thousand|lakh|l)?", text)
    budget = None
    if m:
        n = int(m.group(1).replace(",", "") or 0)
        budget = n * {"k": 1000, "thousand": 1000, "lakh": 100000, "l": 100000}.get(m.group(2) or "", 1) * 100
    wants = sorted({v for k, v in INTERESTS.items() if re.search(rf"\b{k}\b", text)})
    month = next((n for k, n in MONTHS.items() if re.search(rf"\b{k}", text)), None)
    today = now().date()
    day = today + timedelta(days=21)
    if month:
        yr = today.year if month >= today.month else today.year + 1
        day = max(date(yr, month, 15), today + timedelta(days=2))
    international = "international" in text or "abroad" in text
    domestic = "domestic" in text or "india" in text
    pool = [a for i, a in ref.airports().items() if i != o and (not wants or set(wants) & set(a["tags"]))
            and (not international or not ref.is_domestic(o, a["iata"])) and (not domestic or ref.is_domestic(o, a["iata"]))][:14]
    results = await asyncio.gather(*(quick_prices(db, _q(o, a["iata"], day)) for a in pool))
    picks = []
    for a, r in zip(pool, results, strict=True):
        if r[0] is None or (budget and r[0] > budget):
            continue
        picks.append({"iata": a["iata"], "city": a["city"], "country": a["country_name"], "tags": a["tags"], "lowest_price": r[0],
                      "departure_date": day.isoformat(),
                      "why": ", ".join(sorted(set(wants) & set(a["tags"]))) or "matches your search"})
    picks.sort(key=lambda x: x["lowest_price"])
    return {"understood": {"origin": o, "budget": budget, "interests": wants, "date": day.isoformat(),
                           "scope": "international" if international else "domestic" if domestic else "any"},
            "suggestions": picks[:6],
            "note": "Suggestions are ranked by the lowest fare currently found. Visa rules, weather and costs at the destination are not checked here. Simulated suppliers produce simulated prices."}


# ---- flight tracker ----
# ---- live aircraft map (airplanes.live, free community ADS-B data) ----
INDIA_BBOX = (6.0, 67.0, 37.0, 98.0)  # lamin, lomin, lamax, lomax
LIVE_HUBS = ["DEL", "BOM", "BLR", "MAA", "CCU", "HYD", "AMD", "COK", "GAU", "JAI", "LKO", "PNQ"]
NM_PER_DEG = 60.0


LIVE_PROVIDERS = [
    ("airplanes.live", "https://api.airplanes.live/v2/point/{lat}/{lon}/{r}"),
    ("adsb.lol", "https://api.adsb.lol/v2/point/{lat}/{lon}/{r}"),
    ("adsb.fi", "https://opendata.adsb.fi/api/v3/lat/{lat}/lon/{lon}/dist/{r}"),
]


async def _airplanes_circle(c, lat: float, lon: float, radius_nm: float) -> list[dict]:
    import logging

    from app.core.cache import cache_get, cache_set

    key = f"apl:{lat:.1f}:{lon:.1f}:{int(radius_nm)}"
    hit = cache_get(key)
    if hit is not None:
        return hit
    rad = int(min(250, max(10, radius_nm)))
    payload, last = None, None
    for name, url in LIVE_PROVIDERS:
        if cache_get(f"apl-bad:{name}"):
            continue
        try:
            r = await c.get(url.format(lat=f"{lat:.4f}", lon=f"{lon:.4f}", r=rad))
            if r.status_code == 429:
                raise HTTPException(503, "The live map is busy. Try again in a minute.")
            r.raise_for_status()
            payload = r.json()
            break
        except HTTPException:
            raise
        except Exception as exc:
            last = exc
            cache_set(f"apl-bad:{name}", True, 120)
            logging.getLogger("uvicorn.error").warning("%s request failed: %s %s", name, type(exc).__name__, exc)
    if payload is None:
        raise last or RuntimeError("no live aircraft source available")
    out = []
    for ac in payload.get("ac") or payload.get("aircraft") or []:
        if ac.get("lat") is None or ac.get("lon") is None:
            continue
        alt = ac.get("alt_baro")
        ground = alt == "ground"
        out.append({"icao24": ac.get("hex"), "callsign": (ac.get("flight") or "").strip(), "country": None, "lon": ac["lon"], "lat": ac["lat"],
                    "altitude_m": None if ground or not isinstance(alt, (int, float)) else round(alt * 0.3048),
                    "on_ground": ground, "speed_ms": None if ac.get("gs") is None else round(ac["gs"] * 0.514444, 1),
                    "heading": ac.get("track")})
    cache_set(key, out, 15)
    return out


@router.get("/tracker/live")
async def live_aircraft(request: Request, lamin: float = INDIA_BBOX[0], lomin: float = INDIA_BBOX[1], lamax: float = INDIA_BBOX[2],
                        lomax: float = INDIA_BBOX[3], callsign: str | None = None):
    """Live aircraft positions in a bounding box from airplanes.live (free ADS-B community data). Cached 15 s. Coverage is
    patchy over some areas and data can lag by seconds to minutes; this is not for navigation or safety use."""
    rate_limit(request, 30, "live")
    import logging
    import math

    import httpx

    from app.core.cache import cache_get, cache_set

    if not (-90 <= lamin < lamax <= 90 and -180 <= lomin < lomax <= 180) or (lamax - lamin) * (lomax - lomin) > 2500:
        raise HTTPException(400, "Choose a smaller map area")
    key = f"apl-box:{lamin:.1f}:{lomin:.1f}:{lamax:.1f}:{lomax:.1f}"
    data = cache_get(key)
    if data is None:
        clat, clon = (lamin + lamax) / 2, (lomin + lomax) / 2
        half = max((lamax - lamin) * NM_PER_DEG / 2, (lomax - lomin) * NM_PER_DEG * math.cos(math.radians(clat)) / 2)
        if half <= 250:
            circles = [(clat, clon, half * 1.2)]
        else:
            ap = ref.airports()
            circles = [(ap[h]["lat"], ap[h]["lon"], 250.0) for h in LIVE_HUBS
                       if h in ap and lamin <= ap[h]["lat"] <= lamax and lomin <= ap[h]["lon"] <= lomax][:5]
            if not circles:
                circles = [(clat, clon, 250.0)]
        seen, data = set(), []
        try:
            async with httpx.AsyncClient(timeout=10, headers={"User-Agent": "FareFair/1.0"}) as c:
                for i, (la, lo, rad) in enumerate(circles):
                    if i:
                        await asyncio.sleep(1.1)  # airplanes.live allows about 1 request per second
                    for a in await _airplanes_circle(c, la, lo, rad):
                        if a["icao24"] in seen or not (lamin <= a["lat"] <= lamax and lomin <= a["lon"] <= lomax):
                            continue
                        seen.add(a["icao24"])
                        data.append(a)
        except HTTPException:
            raise
        except Exception as exc:
            logging.getLogger("uvicorn.error").warning("airplanes.live request failed: %s %s", type(exc).__name__, exc)
            raise HTTPException(502, "Live aircraft data is not reachable right now.") from exc
        cache_set(key, data, 15)
    if callsign:
        data = [a for a in data if a["callsign"].upper().startswith(callsign.upper())]
    airborne = [a for a in data if not a["on_ground"]]
    return {"source": "community-adsb", "is_simulated": False, "retrieved_at": now().isoformat(), "count": len(airborne), "aircraft": airborne[:600],
            "note": "Live ADS-B data from community feeders (airplanes.live, adsb.lol, adsb.fi). Coverage varies and positions can lag. Not for navigation."}


@router.get("/tracker/{flight_number}")
async def track(flight_number: str, request: Request, flight_date: date | None = None):
    rate_limit(request, 20, "tracker")
    fn = re.sub(r"\s+", "", flight_number.upper())
    if not re.fullmatch(r"[A-Z0-9]{2}\d{1,4}", fn):
        raise HTTPException(400, "Enter a flight number like 6E 2045")
    if settings.flight_status_provider == "aviationstack" and settings.aviationstack_key:
        import httpx

        try:
            async with httpx.AsyncClient(timeout=6) as c:
                r = await c.get("http://api.aviationstack.com/v1/flights", params={"access_key": settings.aviationstack_key, "flight_iata": fn})
            r.raise_for_status()
            data = (r.json().get("data") or [])
            if not data:
                raise HTTPException(404, "No live data found for that flight")
            f = data[0]
            return {"fr24_url": f"https://www.flightradar24.com/data/flights/{fn.lower()}", "flight_number": fn, "source": "aviationstack", "is_simulated": False, "status": f.get("flight_status"),
                    "airline": (f.get("airline") or {}).get("name"),
                    "departure": f.get("departure"), "arrival": f.get("arrival"), "retrieved_at": now().isoformat(),
                    "note": "Data from a third-party flight status provider; it can lag the airline's own information."}
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(502, "The flight status provider is not responding. Try again shortly.") from exc
    if not settings.enable_simulated_suppliers:
        raise HTTPException(503, "Flight status lookup is not connected yet. Use the live map, or open the flight on FlightRadar24.")
    # simulated tracker: deterministic, clearly labelled
    airline = fn[:2]
    seed = sum(ord(c) for c in fn)
    day = flight_date or now().date()
    codes = [i for i in ref.airports() if ref.airports()[i]["country"] == "IN"]
    o, d = codes[seed % len(codes)], codes[(seed * 7 + 3) % len(codes)]
    if o == d:
        d = codes[(seed + 1) % len(codes)]
    delay = (seed % 4) * 10
    status = ["scheduled", "on_time", "delayed", "boarding"][seed % 4]
    return {"fr24_url": f"https://www.flightradar24.com/data/flights/{fn.lower()}", "flight_number": fn, "source": "simulated", "is_simulated": True, "status": status, "airline": ref.airlines().get(airline, {}).get("name", airline),
            "departure": {"airport": o, "scheduled": f"{day}T{8 + seed % 10:02d}:00", "delay_minutes": delay if status == "delayed" else 0,
                          "terminal": str(1 + seed % 3), "gate": f"{chr(65 + seed % 6)}{1 + seed % 20}"},
            "arrival": {"airport": d, "scheduled": f"{day}T{10 + seed % 10:02d}:30"},
            "retrieved_at": now().isoformat(),
            "note": "SIMULATED flight status for demonstration. Connect a flight status provider (FLIGHT_STATUS_PROVIDER) for live data."}
