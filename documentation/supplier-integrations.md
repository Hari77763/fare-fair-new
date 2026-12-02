# Adding a supplier

1. Copy `backend/app/suppliers/partner_template.py`. Implement `FlightSupplier`: `search`, `normalize`, `verify_price`, `get_capabilities`, `get_terms`, `health_check`.
2. Return `OfferDTO`s with the **actual seller**, a full price breakdown (base, taxes, mandatory fees), `booking_url` (for redirect) or `None`, and the fetch time. Never invent a price or mark an unconfirmed fare as live.
3. Register it in `suppliers/registry.py` and add a `Supplier` row (type, TTL, `is_simulated=false`). Store credentials via the admin API (encrypted with Fernet; never returned).
4. Record the supplier's data terms in `SupplierTerms` (may display alongside competitors, may cache, redirect-only). The cache layer honours the TTL.
5. Verification: implement `verify_price` using the supplier's pricing/revalidation endpoint. Only a successful revalidation within `VERIFIED_WINDOW_SECONDS` yields "Verified".
6. Trust: a new supplier is "Not yet rated" until ≥50 evidence events exist. Do not edit trust factors without evidence; every admin change is audit-logged.
7. Scraping is not permitted. If a supplier offers no API or feed, get one in writing or do not list them.

Included: `simulated.py` (5 labelled demo suppliers), `amadeus.py` (OAuth + offers + pricing revalidation; set `AMADEUS_CLIENT_ID/SECRET`), `travelport.py` and `skyscanner.py` (stubs).
