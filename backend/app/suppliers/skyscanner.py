"""Skyscanner Travel API adapter skeleton.

Not enabled: access is commercially approved, not self-service, and the terms restrict caching,
repackaging and redistribution. Before enabling, set cache_ttl_seconds=0 (or the agreed value), keep
may_redistribute=False in supplier_terms, and send travellers to the supplier link the API returns."""
from typing import Any

from app.suppliers.base import FlightSupplier, OfferDTO, SearchQuery, SupplierNotConfigured


class SkyscannerSupplier(FlightSupplier):
    key = "skyscanner"
    name = "Skyscanner"
    supplier_type = "metasearch"
    cache_ttl_seconds = 0

    def __init__(self) -> None:
        super().__init__()
        raise SupplierNotConfigured("Skyscanner partner access has not been granted")

    async def search(self, query: SearchQuery) -> list[OfferDTO]:  # pragma: no cover
        raise SupplierNotConfigured("Skyscanner not configured")

    def normalize(self, raw: Any, query: SearchQuery) -> list[OfferDTO]:  # pragma: no cover
        raise SupplierNotConfigured("Skyscanner not configured")
