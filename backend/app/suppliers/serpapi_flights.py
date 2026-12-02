"""SerpApi "Google Flights" adapter. OFF unless SERPAPI_KEY is set AND ENABLE_SERPAPI_GOOGLE_FLIGHTS=true.

Read this before enabling. Google has no public flights API (QPX Express was shut down). SerpApi is a paid third party that
obtains Google Flights results by scraping, and Google is suing SerpApi over that scraping (filed Dec 2025). FareFair's
original rule was "no scraping", so this adapter is an explicit, opt-in exception: the owner must take the legal decision.
Results are labelled as Google Flights data, are never marked Verified, and redirect to the Google Flights search page."""
from datetime import UTC, datetime

import httpx

from app import reference as ref
from app.core.config import get_settings
from app.suppliers.base import FlightSupplier, OfferDTO, SearchQuery, SegmentDTO, SupplierNotConfigured

API = "https://serpapi.com/search.json"
TRAVEL_CLASS = {"economy": 1, "premium_economy": 2, "business": 3, "first": 4}
UNSPECIFIED = "Details on Google Flights"


def _local(iata: str, text: str) -> datetime:
    """SerpApi times are airport-local, 'YYYY-MM-DD HH:MM'."""
    return ref.local_to_utc(iata, datetime.strptime(text, "%Y-%m-%d %H:%M"))


class SerpApiGoogleFlightsSupplier(FlightSupplier):
    key = "serpapi_google_flights"
    name = "Google Flights (via SerpApi)"
    supplier_type = "metasearch_feed"
    cache_ttl_seconds = 900

    def __init__(self) -> None:
        super().__init__()
        self.settings = get_settings()
        if not (self.settings.serpapi_key and self.settings.enable_serpapi_google_flights):
            raise SupplierNotConfigured("SERPAPI_KEY and ENABLE_SERPAPI_GOOGLE_FLIGHTS=true are both required")

    def get_capabilities(self):
        return {"search": True, "verify_price": False, "booking": False, "redirect": True, "cached_prices": True}

    def get_terms(self):
        t = super().get_terms()
        t.update({"may_cache": True, "max_cache_seconds": self.cache_ttl_seconds, "notes": "Scraped by SerpApi; legal risk accepted by owner."})
        return t

    async def search(self, query: SearchQuery) -> list[OfferDTO]:
        params = {"engine": "google_flights", "departure_id": query.origin, "arrival_id": query.destination,
                  "outbound_date": query.departure_date.isoformat(), "type": 2, "currency": query.currency,
                  "adults": query.adults, "children": query.children, "infants_on_lap": query.infants,
                  "travel_class": TRAVEL_CLASS.get(query.cabin, 1), "hl": "en", "gl": "in", "api_key": self.settings.serpapi_key}
        async with httpx.AsyncClient(timeout=max(self.settings.supplier_timeout_seconds, 15)) as c:
            r = await c.get(API, params=params)
        r.raise_for_status()
        return self.normalize(r.json(), query)

    def normalize(self, raw: dict, query: SearchQuery) -> list[OfferDTO]:
        out: list[OfferDTO] = []
        if raw.get("error"):
            return out
        link = (raw.get("search_metadata") or {}).get("google_flights_url")
        for it in (raw.get("best_flights") or []) + (raw.get("other_flights") or []):
            try:
                segs = []
                for f in it["flights"]:
                    code = str(f["flight_number"]).split()[0].upper()
                    if code not in ref.airlines():
                        raise KeyError(code)  # unknown carrier: skip the whole itinerary rather than guess
                    o, d = f["departure_airport"]["id"], f["arrival_airport"]["id"]
                    segs.append(SegmentDTO(origin=o, destination=d, departure_utc=_local(o, f["departure_airport"]["time"]),
                                           arrival_utc=_local(d, f["arrival_airport"]["time"]), marketing_carrier=code, operating_carrier=code,
                                           flight_number=str(f["flight_number"]).replace(" ", ""), aircraft=f.get("airplane")))
                price = int(float(it["price"]))
            except (KeyError, ValueError, TypeError, IndexError):
                continue  # malformed or unknown row: ignore, never invent data
            # Google shows the price per traveller; fares for the whole party are price x travellers (unverified assumption).
            out.append(OfferDTO(
                supplier_key=self.key, seller_name="Google Flights", seller_type="metasearch", segments=segs, cabin=query.cabin,
                fare_family=UNSPECIFIED, checked_bag_kg=0, cabin_bag_kg=0, refundable=False, cancellation_fee_minor=None,
                change_fee_minor=None, base_fare=price * 100 * max(query.adults + query.children, 1), taxes=0, currency=query.currency,
                booking_url=link, supplier_ref=it.get("booking_token"), fetched_at=datetime.now(UTC)))
        return out
