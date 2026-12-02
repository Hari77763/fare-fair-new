"""Reference data, suppliers and the search/journey/fare/offer entities.
Money is always stored as integer minor units (paise for INR). Timestamps are UTC."""
from datetime import UTC, datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class Airline(Base):
    __tablename__ = "airlines"
    code: Mapped[str] = mapped_column(String(3), primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    country: Mapped[str | None] = mapped_column(String(2))


class Airport(Base):
    __tablename__ = "airports"
    iata: Mapped[str] = mapped_column(String(3), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    city: Mapped[str] = mapped_column(String(80), index=True)
    city_code: Mapped[str | None] = mapped_column(String(3))
    country: Mapped[str] = mapped_column(String(2))
    country_name: Mapped[str] = mapped_column(String(60))
    timezone: Mapped[str] = mapped_column(String(40))
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    tags: Mapped[list] = mapped_column(JSON, default=list)  # beach, culture, city, mountains ...
    nearby: Mapped[list] = mapped_column(JSON, default=list)


class Supplier(Base):
    __tablename__ = "suppliers"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    supplier_type: Mapped[str] = mapped_column(String(30))  # airline_direct, ota, consolidator, gds, ndc, metasearch
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=False)
    capabilities: Mapped[dict] = mapped_column(JSON, default=dict)
    # trust factors, each 0..1; see app/ranking/trust.py for weights
    trust_factors: Mapped[dict] = mapped_column(JSON, default=dict)
    evidence_count: Mapped[int] = mapped_column(Integer, default=0)
    cache_ttl_seconds: Mapped[int] = mapped_column(Integer, default=300)
    encrypted_credentials: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SupplierTerms(Base):
    __tablename__ = "supplier_terms"
    id: Mapped[int] = mapped_column(primary_key=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"), unique=True)
    may_display_alongside_competitors: Mapped[bool] = mapped_column(Boolean, default=True)
    may_cache: Mapped[bool] = mapped_column(Boolean, default=True)
    max_cache_seconds: Mapped[int] = mapped_column(Integer, default=300)
    may_store_raw_response: Mapped[bool] = mapped_column(Boolean, default=False)
    may_redistribute: Mapped[bool] = mapped_column(Boolean, default=False)
    attribution_required: Mapped[str | None] = mapped_column(String(200))
    notes: Mapped[str | None] = mapped_column(Text)


class SupplierApiLog(Base):
    __tablename__ = "supplier_api_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"), index=True)
    operation: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(20))  # ok, timeout, error, circuit_open, cache
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    result_count: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class SearchRequest(Base):
    __tablename__ = "search_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    origin: Mapped[str] = mapped_column(String(3), index=True)
    destination: Mapped[str] = mapped_column(String(3), index=True)
    departure_date: Mapped[str] = mapped_column(String(10))
    return_date: Mapped[str | None] = mapped_column(String(10))
    adults: Mapped[int] = mapped_column(Integer, default=1)
    children: Mapped[int] = mapped_column(Integer, default=0)
    infants: Mapped[int] = mapped_column(Integer, default=0)
    cabin: Mapped[str] = mapped_column(String(20), default="economy")
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    supplier_results: Mapped[list["SearchSupplierResult"]] = relationship(cascade="all, delete-orphan")


class SearchSupplierResult(Base):
    __tablename__ = "search_supplier_results"
    id: Mapped[int] = mapped_column(primary_key=True)
    search_id: Mapped[int] = mapped_column(ForeignKey("search_requests.id"), index=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"))
    status: Mapped[str] = mapped_column(String(20))
    result_count: Mapped[int] = mapped_column(Integer, default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(String(300))


class Journey(Base):
    """Same journey = same ordered sequence of flights, regardless of seller or fare."""
    __tablename__ = "journeys"
    id: Mapped[int] = mapped_column(primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True)
    origin: Mapped[str] = mapped_column(String(3), index=True)
    destination: Mapped[str] = mapped_column(String(3), index=True)
    departure_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    arrival_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    duration_minutes: Mapped[int] = mapped_column(Integer)
    stops: Mapped[int] = mapped_column(Integer, default=0)
    cabin: Mapped[str] = mapped_column(String(20))
    journey_type: Mapped[str] = mapped_column(String(20), default="protected")  # protected | self_transfer
    segments: Mapped[list["FlightSegment"]] = relationship(
        cascade="all, delete-orphan", order_by="FlightSegment.position"
    )


class FlightSegment(Base):
    __tablename__ = "flight_segments"
    id: Mapped[int] = mapped_column(primary_key=True)
    journey_id: Mapped[int] = mapped_column(ForeignKey("journeys.id"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    origin: Mapped[str] = mapped_column(String(3))
    destination: Mapped[str] = mapped_column(String(3))
    departure_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    arrival_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    marketing_carrier: Mapped[str] = mapped_column(String(3))
    operating_carrier: Mapped[str] = mapped_column(String(3))
    flight_number: Mapped[str] = mapped_column(String(8))
    aircraft: Mapped[str | None] = mapped_column(String(30))
    origin_terminal: Mapped[str | None] = mapped_column(String(6))
    destination_terminal: Mapped[str | None] = mapped_column(String(6))


class FareProduct(Base):
    """Same fare product = same journey + same cabin, baggage and ticket conditions."""
    __tablename__ = "fare_products"
    id: Mapped[int] = mapped_column(primary_key=True)
    journey_id: Mapped[int] = mapped_column(ForeignKey("journeys.id"), index=True)
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True)
    cabin: Mapped[str] = mapped_column(String(20))
    fare_family: Mapped[str] = mapped_column(String(40))
    checked_bag_kg: Mapped[int] = mapped_column(Integer, default=0)
    cabin_bag_kg: Mapped[int] = mapped_column(Integer, default=7)
    refundable: Mapped[bool] = mapped_column(Boolean, default=False)
    cancellation_fee_minor: Mapped[int | None] = mapped_column(Integer)
    change_fee_minor: Mapped[int | None] = mapped_column(Integer)  # None = not changeable
    meals_included: Mapped[bool] = mapped_column(Boolean, default=False)
    seat_selection_included: Mapped[bool] = mapped_column(Boolean, default=False)
    journey: Mapped[Journey] = relationship()


class SupplierOffer(Base):
    """One seller's price for one fare product, with a booking link."""
    __tablename__ = "supplier_offers"
    __table_args__ = (UniqueConstraint("fare_product_id", "supplier_id", "seller_name", "pax_key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    fare_product_id: Mapped[int] = mapped_column(ForeignKey("fare_products.id"), index=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"), index=True)
    pax_key: Mapped[str] = mapped_column(String(12), default="1-0-0")  # adults-children-infants the price is for
    seller_name: Mapped[str] = mapped_column(String(80))  # who actually sells the ticket
    seller_type: Mapped[str] = mapped_column(String(30))
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    base_fare: Mapped[int] = mapped_column(Integer)
    taxes: Mapped[int] = mapped_column(Integer)
    supplier_fee: Mapped[int] = mapped_column(Integer, default=0)
    payment_fee: Mapped[int] = mapped_column(Integer, default=0)
    other_mandatory_fees: Mapped[int] = mapped_column(Integer, default=0)
    total_price: Mapped[int] = mapped_column(Integer, index=True)
    booking_url: Mapped[str | None] = mapped_column(String(500))
    supplier_ref: Mapped[str | None] = mapped_column(String(200))
    last_checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verification_status: Mapped[str] = mapped_column(String(20), default="needs_refresh")  # verified|needs_refresh|unavailable
    fare_product: Mapped[FareProduct] = relationship()
    supplier: Mapped[Supplier] = relationship()


class SearchOffer(Base):
    __tablename__ = "search_offers"
    search_id: Mapped[int] = mapped_column(ForeignKey("search_requests.id", ondelete="CASCADE"), primary_key=True)
    offer_id: Mapped[int] = mapped_column(ForeignKey("supplier_offers.id", ondelete="CASCADE"), primary_key=True)


class PriceHistory(Base):
    __tablename__ = "price_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    route: Mapped[str] = mapped_column(String(7), index=True)  # AMD-DEL
    departure_date: Mapped[str] = mapped_column(String(10), index=True)
    journey_id: Mapped[int | None] = mapped_column(ForeignKey("journeys.id"))
    supplier_id: Mapped[int | None] = mapped_column(ForeignKey("suppliers.id"))
    observed_price: Mapped[int] = mapped_column(Integer)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=False)


class PriceVerificationEvent(Base):
    __tablename__ = "price_verification_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    offer_id: Mapped[int] = mapped_column(ForeignKey("supplier_offers.id"), index=True)
    old_total: Mapped[int] = mapped_column(Integer)
    new_total: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
