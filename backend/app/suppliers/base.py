"""Common supplier interface and canonical data structures.

The rest of FareFair never sees a supplier-specific response format. Every adapter converts its
supplier's data into OfferDTO. Money is integer minor units (paise)."""
import time
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime
from typing import Any


class SupplierNotConfigured(RuntimeError):
    pass


@dataclass
class SearchQuery:
    origin: str
    destination: str
    departure_date: date
    adults: int = 1
    children: int = 0
    infants: int = 0
    cabin: str = "economy"
    currency: str = "INR"

    @property
    def passengers(self) -> int:
        return self.adults + self.children + self.infants

    def cache_key(self) -> str:
        return (
            f"{self.origin}-{self.destination}-{self.departure_date}-{self.adults}-{self.children}-"
            f"{self.infants}-{self.cabin}-{self.currency}"
        )


@dataclass
class SegmentDTO:
    origin: str
    destination: str
    departure_utc: datetime
    arrival_utc: datetime
    marketing_carrier: str
    operating_carrier: str
    flight_number: str
    aircraft: str | None = None
    origin_terminal: str | None = None
    destination_terminal: str | None = None


@dataclass
class OfferDTO:
    supplier_key: str
    seller_name: str
    seller_type: str
    segments: list[SegmentDTO]
    cabin: str
    fare_family: str
    checked_bag_kg: int
    cabin_bag_kg: int
    refundable: bool
    cancellation_fee_minor: int | None
    change_fee_minor: int | None
    base_fare: int
    taxes: int
    supplier_fee: int = 0
    payment_fee: int = 0
    other_mandatory_fees: int = 0
    currency: str = "INR"
    booking_url: str | None = None
    supplier_ref: str | None = None
    meals_included: bool = False
    seat_selection_included: bool = False
    fetched_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @property
    def total_price(self) -> int:
        """P_total = base + taxes + mandatory fees. Optional services are never included."""
        return self.base_fare + self.taxes + self.supplier_fee + self.payment_fee + self.other_mandatory_fees

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "OfferDTO":
        d = dict(d)
        d["segments"] = [
            SegmentDTO(**{**s, "departure_utc": _dt(s["departure_utc"]), "arrival_utc": _dt(s["arrival_utc"])})
            for s in d["segments"]
        ]
        d["fetched_at"] = _dt(d["fetched_at"])
        return cls(**d)


def _dt(v: str | datetime) -> datetime:
    return v if isinstance(v, datetime) else datetime.fromisoformat(v)


@dataclass
class VerifyResult:
    status: str  # verified | unavailable | needs_refresh (supplier cannot verify)
    total_price: int | None = None
    base_fare: int | None = None
    taxes: int | None = None
    message: str | None = None


class CircuitBreaker:
    """Opens after repeated failures so a broken supplier does not slow every search."""

    def __init__(self, threshold: int = 3, cooldown: float = 30.0):
        self.threshold, self.cooldown = threshold, cooldown
        self.failures = 0
        self.opened_at: float | None = None

    @property
    def is_open(self) -> bool:
        if self.opened_at is None:
            return False
        if time.monotonic() - self.opened_at >= self.cooldown:
            self.opened_at, self.failures = None, 0  # half-open: allow a trial request
            return False
        return True

    def record_success(self) -> None:
        self.failures, self.opened_at = 0, None

    def record_failure(self) -> None:
        self.failures += 1
        if self.failures >= self.threshold:
            self.opened_at = time.monotonic()


class FlightSupplier(ABC):
    key: str
    name: str
    supplier_type: str
    is_simulated: bool = False
    cache_ttl_seconds: int = 300  # each adapter enforces its own contractual caching policy
    requests_per_minute: int = 60

    def __init__(self) -> None:
        self.breaker = CircuitBreaker()

    @abstractmethod
    async def search(self, query: SearchQuery) -> list[OfferDTO]:
        """Fetch supplier inventory and return canonical offers (call normalize() internally)."""

    @abstractmethod
    def normalize(self, raw: Any, query: SearchQuery) -> list[OfferDTO]:
        """Convert a raw supplier response into canonical offers."""

    async def verify_price(self, offer_ref: str, expected_total: int) -> VerifyResult:
        """Revalidate a price. Default: supplier cannot verify, so the offer stays 'needs_refresh'."""
        return VerifyResult(status="needs_refresh", message="This supplier does not support price revalidation.")

    def get_capabilities(self) -> dict[str, Any]:
        return {"search": True, "verify_price": False, "booking": False, "redirect": True}

    def get_terms(self) -> dict[str, Any]:
        return {
            "may_display_alongside_competitors": True,
            "may_cache": self.cache_ttl_seconds > 0,
            "max_cache_seconds": self.cache_ttl_seconds,
            "may_store_raw_response": False,
            "may_redistribute": False,
        }

    async def health_check(self) -> bool:
        return not self.breaker.is_open
