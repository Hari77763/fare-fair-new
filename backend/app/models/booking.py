"""Booking, seats, add-ons, payments, refunds, coupons and loyalty.
Booking states are modelled explicitly: pending, confirmed, ticketed, failed, cancelled, changed, refunded."""
from datetime import date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.models.catalog import utcnow

BOOKING_STATES = ("pending", "confirmed", "ticketed", "failed", "cancelled", "changed", "refunded")
PAYMENT_STATES = ("initiated", "pending", "succeeded", "failed", "reversed", "refunded")


class Booking(Base):
    __tablename__ = "bookings"
    id: Mapped[int] = mapped_column(primary_key=True)
    reference: Mapped[str] = mapped_column(String(10), unique=True, index=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(80), unique=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    payment_status: Mapped[str] = mapped_column(String(20), default="initiated")
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True)
    pnr: Mapped[str | None] = mapped_column(String(10))
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    fare_total: Mapped[int] = mapped_column(Integer)
    addons_total: Mapped[int] = mapped_column(Integer, default=0)
    seats_total: Mapped[int] = mapped_column(Integer, default=0)
    discount_total: Mapped[int] = mapped_column(Integer, default=0)
    grand_total: Mapped[int] = mapped_column(Integer)
    coupon_code: Mapped[str | None] = mapped_column(String(30))
    contact_email: Mapped[str] = mapped_column(String(200))
    contact_phone: Mapped[str] = mapped_column(String(20))
    gst_details: Mapped[dict | None] = mapped_column(JSON)
    terms_accepted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    hold_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    items: Mapped[list["BookingItem"]] = relationship(cascade="all, delete-orphan")
    passengers: Mapped[list["BookingPassenger"]] = relationship(cascade="all, delete-orphan")
    addons: Mapped[list["BookingAddon"]] = relationship(cascade="all, delete-orphan")
    seats: Mapped[list["SeatAssignment"]] = relationship(cascade="all, delete-orphan")
    payments: Mapped[list["Payment"]] = relationship(cascade="all, delete-orphan")
    refunds: Mapped[list["Refund"]] = relationship(cascade="all, delete-orphan")


class BookingItem(Base):
    """One priced offer inside a booking (one per leg of a round-trip or multi-city trip)."""
    __tablename__ = "booking_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id"), index=True)
    offer_id: Mapped[int] = mapped_column(ForeignKey("supplier_offers.id"))
    journey_id: Mapped[int] = mapped_column(ForeignKey("journeys.id"))
    leg_index: Mapped[int] = mapped_column(Integer, default=0)
    price: Mapped[int] = mapped_column(Integer)  # total for all passengers, minor units
    snapshot: Mapped[dict] = mapped_column(JSON, default=dict)  # fare conditions at time of booking


class BookingPassenger(Base):
    __tablename__ = "booking_passengers"
    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id"), index=True)
    type: Mapped[str] = mapped_column(String(10))  # adult | child | infant
    first_name: Mapped[str] = mapped_column(String(60))
    middle_name: Mapped[str | None] = mapped_column(String(60))
    last_name: Mapped[str] = mapped_column(String(60))
    date_of_birth: Mapped[date] = mapped_column(Date)
    gender: Mapped[str | None] = mapped_column(String(10))
    nationality: Mapped[str | None] = mapped_column(String(2))
    passport_number_enc: Mapped[str | None] = mapped_column(Text)
    passport_expiry: Mapped[date | None] = mapped_column(Date)
    frequent_flyer: Mapped[str | None] = mapped_column(String(30))
    special_requests: Mapped[list] = mapped_column(JSON, default=list)


class SeatAssignment(Base):
    __tablename__ = "seat_assignments"
    __table_args__ = (
        # one live holder per seat per journey; cancelled/expired rows are deleted, which frees the seat
        UniqueConstraint("journey_id", "segment_position", "seat", name="uq_seat_once"),
        Index("ix_seat_booking", "booking_id"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id"))
    passenger_id: Mapped[int] = mapped_column(ForeignKey("booking_passengers.id"))
    journey_id: Mapped[int] = mapped_column(ForeignKey("journeys.id"))
    segment_position: Mapped[int] = mapped_column(Integer, default=0)
    seat: Mapped[str] = mapped_column(String(4))
    price: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(12), default="held")  # held | confirmed


class BookingAddon(Base):
    __tablename__ = "booking_addons"
    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id"), index=True)
    passenger_id: Mapped[int | None] = mapped_column(ForeignKey("booking_passengers.id"))
    code: Mapped[str] = mapped_column(String(30))
    label: Mapped[str] = mapped_column(String(80))
    price: Mapped[int] = mapped_column(Integer)
    refundable: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(12), default="pending")  # pending | confirmed | cancelled


class Payment(Base):
    __tablename__ = "payments"
    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id"), index=True)
    idempotency_key: Mapped[str] = mapped_column(String(80), unique=True)
    provider: Mapped[str] = mapped_column(String(20), default="simulated")
    method: Mapped[str] = mapped_column(String(20))  # upi | card | netbanking | wallet
    status: Mapped[str] = mapped_column(String(12), default="initiated")
    amount: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    provider_ref: Mapped[str | None] = mapped_column(String(60))
    failure_reason: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class WebhookEvent(Base):
    __tablename__ = "webhook_events"
    event_id: Mapped[str] = mapped_column(String(60), primary_key=True)  # makes webhook handling idempotent
    provider: Mapped[str] = mapped_column(String(20))
    payload: Mapped[dict] = mapped_column(JSON)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Refund(Base):
    __tablename__ = "refunds"
    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id"), index=True)
    payment_id: Mapped[int | None] = mapped_column(ForeignKey("payments.id"))
    amount: Mapped[int] = mapped_column(Integer)
    cancellation_fee: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(12), default="requested")  # requested | processing | completed | rejected
    breakdown: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Coupon(Base):
    __tablename__ = "coupons"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(30), unique=True)
    description: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(10))  # percent | flat
    value: Mapped[int] = mapped_column(Integer)  # percent, or minor units for flat
    max_discount: Mapped[int | None] = mapped_column(Integer)
    min_spend: Mapped[int] = mapped_column(Integer, default=0)
    first_booking_only: Mapped[bool] = mapped_column(Boolean, default=False)
    student_only: Mapped[bool] = mapped_column(Boolean, default=False)
    routes: Mapped[list] = mapped_column(JSON, default=list)  # ["AMD-DEL"], empty = any
    airlines: Mapped[list] = mapped_column(JSON, default=list)
    valid_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    valid_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    usage_limit: Mapped[int | None] = mapped_column(Integer)
    per_user_limit: Mapped[int] = mapped_column(Integer, default=1)
    budget: Mapped[int | None] = mapped_column(Integer)  # total discount budget, minor units
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class CouponUsage(Base):
    __tablename__ = "coupon_usage"
    id: Mapped[int] = mapped_column(primary_key=True)
    coupon_id: Mapped[int] = mapped_column(ForeignKey("coupons.id"), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id"))
    discount: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class LoyaltyTransaction(Base):
    __tablename__ = "loyalty_transactions"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    points: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(60))
    booking_id: Mapped[int | None] = mapped_column(ForeignKey("bookings.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
