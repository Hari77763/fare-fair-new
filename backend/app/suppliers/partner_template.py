"""Template for adding a new supplier. Copy this file, rename the class, then register it in registry.py.

Checklist before enabling a supplier in production:
  1. Written permission to display, cache and (if needed) store its prices next to competitors.
  2. Set cache_ttl_seconds to the contractual maximum (0 if caching is not permitted).
  3. normalize() returns OfferDTO with total price split into base, taxes and mandatory fees (minor units).
  4. seller_name is the entity that will actually sell the ticket, which may differ from the data source.
  5. booking_url (or a documented booking flow) is provided, and verify_price() is implemented if the
     supplier offers a revalidation call.
  6. Add rows to suppliers and supplier_terms (see app/seed.py) and encrypt credentials with encrypt_secret().
"""
from typing import Any

from app.suppliers.base import FlightSupplier, OfferDTO, SearchQuery, SupplierNotConfigured, VerifyResult


class PartnerTemplateSupplier(FlightSupplier):
    key = "partner_template"
    name = "Partner (template)"
    supplier_type = "ota"
    cache_ttl_seconds = 300

    def __init__(self) -> None:
        super().__init__()
        raise SupplierNotConfigured("This is a template; copy and implement it")

    async def search(self, query: SearchQuery) -> list[OfferDTO]:  # pragma: no cover
        raw = {}  # call the supplier's API here, with a timeout, using credentials from settings
        return self.normalize(raw, query)

    def normalize(self, raw: Any, query: SearchQuery) -> list[OfferDTO]:  # pragma: no cover
        return []

    async def verify_price(self, offer_ref: str, expected_total: int) -> VerifyResult:  # pragma: no cover
        return VerifyResult("needs_refresh")
