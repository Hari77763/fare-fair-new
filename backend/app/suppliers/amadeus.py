"""Amadeus Self-Service adapter (Flight Offers Search + Flight Offers Price).

Enabled only when AMADEUS_CLIENT_ID / AMADEUS_CLIENT_SECRET are set. Uses the official REST API; no scraping.
Self-service data does not include a consumer booking URL, so offers have booking_url=None until a booking
or referral agreement is in place. Raw offers are kept only in the short-lived cache (never in the database)
because they are needed to call the pricing endpoint for revalidation."""
import time
from datetime import datetime
from decimal import Decimal
from typing import Any

import httpx

from app import reference as ref
from app.core.cache import cache_get, cache_set
from app.core.config import get_settings
from app.suppliers.base import FlightSupplier, OfferDTO, SearchQuery, SegmentDTO, SupplierNotConfigured, VerifyResult

CABINS = {"economy": "ECONOMY", "premium_economy": "PREMIUM_ECONOMY", "business": "BUSINESS", "first": "FIRST"}


def _minor(amount: str | float | None) -> int:
    return int((Decimal(str(amount or 0)) * 100).to_integral_value())


class AmadeusSupplier(FlightSupplier):
    key = "amadeus"
    name = "Amadeus"
    supplier_type = "gds"
    cache_ttl_seconds = 300
    RAW_TTL = 20 * 60

    def __init__(self) -> None:
        super().__init__()
        self.settings = get_settings()
        if not (self.settings.amadeus_client_id and self.settings.amadeus_client_secret):
            raise SupplierNotConfigured("Amadeus credentials are not set")
        self._token: str | None = None
        self._token_expiry = 0.0

    def get_capabilities(self):
        return {"search": True, "verify_price": True, "booking": False, "redirect": False}

    async def _auth(self, client: httpx.AsyncClient) -> str:
        if self._token and time.time() < self._token_expiry - 30:
            return self._token
        r = await client.post(
            f"{self.settings.amadeus_base_url}/v1/security/oauth2/token",
            data={"grant_type": "client_credentials", "client_id": self.settings.amadeus_client_id,
                  "client_secret": self.settings.amadeus_client_secret},
        )
        r.raise_for_status()
        body = r.json()
        self._token, self._token_expiry = body["access_token"], time.time() + int(body["expires_in"])
        return self._token

    async def search(self, query: SearchQuery) -> list[OfferDTO]:
        params = {
            "originLocationCode": query.origin, "destinationLocationCode": query.destination,
            "departureDate": query.departure_date.isoformat(), "adults": query.adults,
            "travelClass": CABINS.get(query.cabin, "ECONOMY"), "currencyCode": query.currency, "max": 50,
        }
        if query.children:
            params["children"] = query.children
        if query.infants:
            params["infants"] = query.infants
        async with httpx.AsyncClient(timeout=self.settings.supplier_timeout_seconds) as client:
            token = await self._auth(client)
            r = await client.get(f"{self.settings.amadeus_base_url}/v2/shopping/flight-offers", params=params,
                                 headers={"Authorization": f"Bearer {token}"})
            r.raise_for_status()
            return self.normalize(r.json(), query)

    def normalize(self, raw: dict[str, Any], query: SearchQuery) -> list[OfferDTO]:
        carriers = raw.get("dictionaries", {}).get("carriers", {})
        aircraft = raw.get("dictionaries", {}).get("aircraft", {})
        offers: list[OfferDTO] = []
        for item in raw.get("data", []):
            try:
                itinerary = item["itineraries"][0]
                segments = []
                for s in itinerary["segments"]:
                    dep_local = datetime.fromisoformat(s["departure"]["at"])
                    arr_local = datetime.fromisoformat(s["arrival"]["at"])
                    o, d = s["departure"]["iataCode"], s["arrival"]["iataCode"]
                    segments.append(SegmentDTO(
                        origin=o, destination=d,
                        departure_utc=ref.local_to_utc(o, dep_local) if o in ref.airports() else dep_local,
                        arrival_utc=ref.local_to_utc(d, arr_local) if d in ref.airports() else arr_local,
                        marketing_carrier=s["carrierCode"], operating_carrier=s.get("operating", {}).get("carrierCode", s["carrierCode"]),
                        flight_number=f"{s['carrierCode']}{s['number']}",
                        aircraft=aircraft.get(s.get("aircraft", {}).get("code", ""), None),
                        origin_terminal=s["departure"].get("terminal"), destination_terminal=s["arrival"].get("terminal"),
                    ))
                price = item["price"]
                fees = sum(_minor(f["amount"]) for f in price.get("fees", []) if f.get("type") == "SUPPLIER")
                total = _minor(price["grandTotal"])
                base = _minor(price["base"])
                fare = item["travelerPricings"][0]["fareDetailsBySegment"][0]
                bags = fare.get("includedCheckedBags", {})
                checked = int(bags.get("weight") or (bags.get("quantity", 0) * 23))
                ref_id = f"amadeus:{item['id']}:{query.cache_key()}"
                cache_set(f"amadeus:raw:{ref_id}", item, self.RAW_TTL)
                offers.append(OfferDTO(
                    supplier_key=self.key, seller_name=carriers.get(segments[0].marketing_carrier, segments[0].marketing_carrier),
                    seller_type="gds", segments=segments, cabin=query.cabin, fare_family=fare.get("brandedFare", fare.get("fareBasis", "Standard")),
                    checked_bag_kg=checked, cabin_bag_kg=7, refundable=False, cancellation_fee_minor=None, change_fee_minor=None,
                    base_fare=base, taxes=max(total - base - fees, 0), supplier_fee=fees, currency=price["currency"],
                    booking_url=None, supplier_ref=ref_id,
                ))
            except (KeyError, ValueError, IndexError):
                continue  # skip malformed offers rather than failing the whole response
        return offers

    async def verify_price(self, offer_ref: str, expected_total: int) -> VerifyResult:
        raw = cache_get(f"amadeus:raw:{offer_ref}")
        if not raw:
            return VerifyResult("needs_refresh", message="Offer expired from cache; search again to refresh.")
        async with httpx.AsyncClient(timeout=self.settings.supplier_timeout_seconds) as client:
            token = await self._auth(client)
            r = await client.post(
                f"{self.settings.amadeus_base_url}/v1/shopping/flight-offers/pricing",
                json={"data": {"type": "flight-offers-pricing", "flightOffers": [raw]}},
                headers={"Authorization": f"Bearer {token}"},
            )
        if r.status_code in (400, 404, 409):
            return VerifyResult("unavailable", message="Amadeus could not confirm this fare.")
        r.raise_for_status()
        priced = r.json()["data"]["flightOffers"][0]["price"]
        return VerifyResult("verified", total_price=_minor(priced["grandTotal"]), base_fare=_minor(priced["base"]))
