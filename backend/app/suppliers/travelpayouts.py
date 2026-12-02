"""Travelpayouts / Aviasales Data API adapter (official affiliate API, no scraping).

Returns the lowest *recently found* direct fares from the Aviasales price index, with a deep link to the seller search.
These are cached fares: they can be hours or days old and are NEVER shown as verified. The seller's page is the source of
truth for price, times, delays and cancellations. Enabled only when TRAVELPAYOUTS_TOKEN is set; TRAVELPAYOUTS_MARKER adds
your affiliate id to the redirect link."""
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

import httpx

from app import reference as ref
from app.core.config import get_settings
from app.suppliers.base import FlightSupplier, OfferDTO, SearchQuery, SegmentDTO, SupplierNotConfigured

UNSPECIFIED = "Details on seller's site"
API = "https://api.travelpayouts.com/aviasales/v3/prices_for_dates"


def _utc(iso: str) -> datetime:
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(UTC)


class TravelpayoutsSupplier(FlightSupplier):
    key = "travelpayouts"
    name = "Aviasales (price index)"
    supplier_type = "metasearch_feed"
    cache_ttl_seconds = 900

    def __init__(self) -> None:
        super().__init__()
        self.settings = get_settings()
        if not self.settings.travelpayouts_token:
            raise SupplierNotConfigured("TRAVELPAYOUTS_TOKEN is not set")

    def get_capabilities(self):
        return {"search": True, "verify_price": False, "booking": False, "redirect": True, "direct_flights_only": True, "cached_prices": True}

    def get_terms(self):
        t = super().get_terms()
        t.update({"may_cache": True, "max_cache_seconds": self.cache_ttl_seconds, "notes": "Cached fares; redirect to seller to book."})
        return t

    async def search(self, query: SearchQuery) -> list[OfferDTO]:
        params = {"origin": query.origin, "destination": query.destination, "departure_at": query.departure_date.isoformat(), "currency": "inr",
                  "direct": "true", "one_way": "true", "sorting": "price", "limit": 30, "token": self.settings.travelpayouts_token}
        async with httpx.AsyncClient(timeout=self.settings.supplier_timeout_seconds) as c:
            r = await c.get(API, params=params, headers={"accept-encoding": "gzip"})
        r.raise_for_status()
        return self.normalize(r.json(), query)

    def normalize(self, raw, query: SearchQuery) -> list[OfferDTO]:
        out: list[OfferDTO] = []
        if not raw.get("success", True):
            return out
        for d in raw.get("data", []):
            try:
                if d.get("transfers", 0) != 0 or not d.get("price"):
                    continue
                dep = _utc(d["departure_at"])
                arr = dep + timedelta(minutes=int(d.get("duration_to") or d.get("duration") or 0))
                carrier = str(d.get("airline") or "").upper()
                if carrier not in ref.airlines():
                    continue  # unknown carrier: skip rather than guess
                seg = SegmentDTO(origin=d.get("origin_airport") or query.origin, destination=d.get("destination_airport") or query.destination,
                                 departure_utc=dep, arrival_utc=arr, marketing_carrier=carrier, operating_carrier=carrier,
                                 flight_number=f"{carrier}{d.get('flight_number', '')}")
                link = d.get("link") or ""
                url = "https://www.aviasales.com" + link if link.startswith("/") else None
                if url and self.settings.travelpayouts_marker:
                    url += ("&" if "?" in url else "?") + urlencode({"marker": self.settings.travelpayouts_marker})
                out.append(OfferDTO(
                    supplier_key=self.key, seller_name="Aviasales (compares sellers)", seller_type="metasearch", segments=[seg], cabin="economy",
                    fare_family=UNSPECIFIED, checked_bag_kg=0, cabin_bag_kg=0, refundable=False, cancellation_fee_minor=None, change_fee_minor=None,
                    base_fare=int(round(float(d["price"]) * 100)), taxes=0, currency="INR", booking_url=url,
                    supplier_ref=None, fetched_at=datetime.now(UTC)))
            except (KeyError, ValueError, TypeError):
                continue  # malformed row: ignore, never invent data
        return out
