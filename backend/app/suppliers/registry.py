"""Builds the set of live supplier adapters. Adding a supplier = write an adapter, add it here."""
import logging

from app.core.config import get_settings
from app.suppliers.base import FlightSupplier, SupplierNotConfigured
from app.suppliers.simulated import build_simulated_suppliers

log = logging.getLogger("farefair.suppliers")
_adapters: dict[str, FlightSupplier] | None = None


def get_adapters() -> dict[str, FlightSupplier]:
    global _adapters
    if _adapters is not None:
        return _adapters
    settings = get_settings()
    adapters: dict[str, FlightSupplier] = {}
    if settings.enable_simulated_suppliers:
        for s in build_simulated_suppliers():
            adapters[s.key] = s
    from app.suppliers.amadeus import AmadeusSupplier
    from app.suppliers.serpapi_flights import SerpApiGoogleFlightsSupplier
    from app.suppliers.skyscanner import SkyscannerSupplier
    from app.suppliers.travelpayouts import TravelpayoutsSupplier
    from app.suppliers.travelport import TravelportSupplier

    for cls in (AmadeusSupplier, TravelpayoutsSupplier, SerpApiGoogleFlightsSupplier, TravelportSupplier, SkyscannerSupplier):
        try:
            a = cls()
            adapters[a.key] = a
        except SupplierNotConfigured as exc:
            log.info("Supplier %s not enabled: %s", cls.__name__, exc)
    _adapters = adapters
    return adapters


def reset_adapters() -> None:
    global _adapters
    _adapters = None
