"""Travelport adapter skeleton (GDS + NDC).

Not enabled: requires a Travelport commercial agreement and credentials. Implement search() against the
Travelport air search/offer APIs and honour the documented search-reference validity windows, which differ
for GDS and NDC content, via cache_ttl_seconds and verify_price()."""
from typing import Any

from app.suppliers.base import FlightSupplier, OfferDTO, SearchQuery, SupplierNotConfigured


class TravelportSupplier(FlightSupplier):
    key = "travelport"
    name = "Travelport"
    supplier_type = "gds"
    cache_ttl_seconds = 300

    def __init__(self) -> None:
        super().__init__()
        raise SupplierNotConfigured("Travelport integration requires a commercial agreement and credentials")

    async def search(self, query: SearchQuery) -> list[OfferDTO]:  # pragma: no cover
        raise SupplierNotConfigured("Travelport not configured")

    def normalize(self, raw: Any, query: SearchQuery) -> list[OfferDTO]:  # pragma: no cover
        raise SupplierNotConfigured("Travelport not configured")
