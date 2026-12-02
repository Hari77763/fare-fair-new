"""In-memory reference data loaded from database/seeds (also loaded into the DB by app.seed)."""
import json
import math
import os
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo


def seeds_dir() -> Path:
    env = os.environ.get("SEEDS_DIR")
    if env:
        return Path(env)
    here = Path(__file__).resolve()
    for candidate in (here.parents[2] / "database" / "seeds", here.parents[1] / "seeds", Path("/app/seeds")):
        if candidate.exists():
            return candidate
    raise FileNotFoundError("Seed directory not found; set SEEDS_DIR")


@lru_cache
def airports() -> dict[str, dict]:
    rows = json.loads((seeds_dir() / "airports.json").read_text())
    keys = ["iata", "name", "city", "city_code", "country", "country_name", "timezone", "lat", "lon", "tags", "nearby"]
    return {r[0]: dict(zip(keys, r, strict=True)) for r in rows}


@lru_cache
def airlines() -> dict[str, dict]:
    rows = json.loads((seeds_dir() / "airlines.json").read_text())
    return {r[0]: {"code": r[0], "name": r[1], "country": r[2]} for r in rows}


def airport(iata: str) -> dict:
    a = airports().get(iata.upper())
    if not a:
        raise KeyError(iata)
    return a


def distance_km(a: str, b: str) -> float:
    pa, pb = airport(a), airport(b)
    lat1, lon1, lat2, lon2 = map(math.radians, (pa["lat"], pa["lon"], pb["lat"], pb["lon"]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def is_domestic(a: str, b: str) -> bool:
    return airport(a)["country"] == airport(b)["country"]


def local_to_utc(iata: str, local_naive: datetime) -> datetime:
    return local_naive.replace(tzinfo=ZoneInfo(airport(iata)["timezone"])).astimezone(ZoneInfo("UTC"))


def to_local(iata: str, utc_dt: datetime) -> datetime:
    return utc_dt.astimezone(ZoneInfo(airport(iata)["timezone"]))


def resolve_city_codes(code: str) -> list[str]:
    """LON -> [LHR, LGW]; a plain airport code returns itself."""
    code = code.upper()
    if code in airports():
        return [code]
    members = [i for i, a in airports().items() if a.get("city_code") == code]
    return members


def parse_date(value: str) -> date:
    return date.fromisoformat(value)
