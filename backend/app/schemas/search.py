from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app import reference as ref
from app.ranking import Filters

Cabin = Literal["economy", "premium_economy", "business", "first"]


class FilterParams(BaseModel):
    direct_only: bool = False
    max_stops: int | None = Field(None, ge=0, le=3)
    airlines: list[str] = []
    dep_from_hour: float | None = Field(None, ge=0, le=24)
    dep_to_hour: float | None = Field(None, ge=0, le=24)
    arr_from_hour: float | None = Field(None, ge=0, le=24)
    arr_to_hour: float | None = Field(None, ge=0, le=24)
    max_duration_minutes: int | None = Field(None, ge=30)
    max_layover_minutes: int | None = Field(None, ge=0)
    connecting_airports: list[str] = []
    min_checked_bag_kg: int | None = Field(None, ge=0)
    refundable_only: bool = False
    fare_families: list[str] = []
    trusted_only: bool = False
    sources: list[str] = []
    verified_only: bool = False
    max_price: int | None = Field(None, ge=0, description="minor units")
    sort: Literal["cheapest", "fastest", "earliest", "latest", "best"] = "best"

    def to_filters(self) -> Filters:
        return Filters(**self.model_dump())


class SearchIn(BaseModel):
    origin: str = Field(min_length=3, max_length=3)
    destination: str = Field(min_length=3, max_length=3)
    departure_date: date
    adults: int = Field(1, ge=1, le=9)
    children: int = Field(0, ge=0, le=8)
    infants: int = Field(0, ge=0, le=4)
    cabin: Cabin = "economy"
    currency: str = Field("INR", min_length=3, max_length=3)
    include_nearby: bool = False
    filters: FilterParams = FilterParams()

    @field_validator("origin", "destination")
    @classmethod
    def _upper(cls, v: str) -> str:
        v = v.upper()
        if not ref.resolve_city_codes(v):
            raise ValueError(f"Unknown airport or city code: {v}")
        return v

    @model_validator(mode="after")
    def _rules(self):
        if self.origin == self.destination:
            raise ValueError("Origin and destination must be different")
        if self.adults + self.children + self.infants > 9:
            raise ValueError("A booking can include at most 9 passengers")
        if self.infants > self.adults:
            raise ValueError("Each infant must travel with an adult")
        today = date.today()
        if self.departure_date < today - timedelta(days=1):
            raise ValueError("Departure date is in the past")
        if self.departure_date > today + timedelta(days=361):
            raise ValueError("Flights can be searched up to 361 days ahead")
        return self
