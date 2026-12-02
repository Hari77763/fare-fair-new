import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

NAME_RE = re.compile(r"^[A-Za-z][A-Za-z '\-]{0,59}$")


class PassengerIn(BaseModel):
    type: Literal["adult", "child", "infant"] = "adult"
    first_name: str
    middle_name: str | None = None
    last_name: str
    date_of_birth: date
    gender: Literal["male", "female", "other"] | None = None
    nationality: str | None = Field(None, min_length=2, max_length=2)
    passport_number: str | None = Field(None, max_length=20)
    passport_expiry: date | None = None
    frequent_flyer: str | None = Field(None, max_length=30)
    special_requests: list[str] = []

    @field_validator("first_name", "last_name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = v.strip()
        if not NAME_RE.match(v):
            raise ValueError("Use letters only, exactly as on the travel document")
        return v


class SeatIn(BaseModel):
    passenger_index: int = Field(ge=0)
    segment_position: int = Field(0, ge=0)
    leg_index: int = Field(0, ge=0)
    seat: str = Field(pattern=r"^\d{1,2}[A-K]$")


class AddonIn(BaseModel):
    code: str
    passenger_index: int | None = None


class GstIn(BaseModel):
    gstin: str = Field(pattern=r"^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
    company_name: str = Field(min_length=2, max_length=120)
    address: str = Field(min_length=5, max_length=250)


class BookingIn(BaseModel):
    offer_ids: list[int] = Field(min_length=1, max_length=6)
    passengers: list[PassengerIn] = Field(min_length=1, max_length=9)
    contact_email: EmailStr
    contact_phone: str = Field(pattern=r"^\+?\d{10,14}$")
    seats: list[SeatIn] = []
    addons: list[AddonIn] = []
    coupon_code: str | None = None
    gst: GstIn | None = None
    expected_total: int | None = Field(None, description="Sum of offer totals the customer saw, minor units")
    accept_terms: bool
    idempotency_key: str | None = Field(None, max_length=80)


class PaymentInitIn(BaseModel):
    booking_reference: str
    method: Literal["upi", "card", "netbanking", "wallet"]
    idempotency_key: str = Field(min_length=8, max_length=80)


class CouponCheckIn(BaseModel):
    code: str
    offer_ids: list[int]
    booking_reference: str | None = None


class LookupIn(BaseModel):
    reference: str
    email: EmailStr


class ChangeRequestIn(BaseModel):
    new_departure_date: date | None = None
    reason: str = Field(min_length=3, max_length=500)
    email: EmailStr | None = None
