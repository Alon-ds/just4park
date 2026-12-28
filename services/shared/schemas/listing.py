import datetime
import uuid
from decimal import Decimal
from typing import Any, Literal, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from services.shared.models.listing import ListingState, PackageType
from services.shared.models.user import DEFAULT_CITY
from services.shared.schemas.booking import UTCDatetime


class AvailabilityWindowCreate(BaseModel):
    """Request body to add a period when a listing is available, with its package type and price."""

    start_at: AwareDatetime
    end_at: AwareDatetime
    package_type: PackageType
    price: Decimal = Field(ge=0, max_digits=10, decimal_places=2)

    @model_validator(mode="after")
    def _end_after_start(self) -> Self:
        """Check that the end time is after the start time."""
        if self.end_at <= self.start_at:
            raise ValueError("end_at must be after start_at")
        return self


class AvailabilityWindowOut(BaseModel):
    """An availability window in a response."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    start_at: UTCDatetime
    end_at: UTCDatetime
    package_type: PackageType
    price: Decimal


class ListingImageOut(BaseModel):
    """A listing photo in a response: its URL, position and whether it is the cover."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    listing_id: uuid.UUID
    content_type: str
    size_bytes: int
    position: int
    is_cover: bool
    url: str


class ListingCreate(BaseModel):
    """Request body to create a listing: its location, access type, vehicle limits, availability
    and descriptive details.
    """

    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    city: str = DEFAULT_CITY
    access_type: str
    parking_right_type: str
    rental_eligibility: str
    vehicle_limits: dict[str, Any] | None = None
    listing_metadata: dict[str, Any] | None = None
    availability_windows: list[AvailabilityWindowCreate] = Field(min_length=1)


class ListingUpdate(BaseModel):
    """Partial update: omitted fields are left unchanged."""

    access_type: str | None = None
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    city: str | None = Field(default=None, min_length=1, max_length=100)
    state: ListingState | None = None
    parking_right_type: str | None = None
    rental_eligibility: str | None = None
    access_instructions: str | None = Field(default=None, max_length=4000)
    vehicle_limits: dict[str, Any] | None = None
    listing_metadata: dict[str, Any] | None = None
    availability_windows: list[AvailabilityWindowCreate] | None = Field(default=None, min_length=1)


class ListingOut(BaseModel):
    """A listing in a response (without the host-only details)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    host_id: uuid.UUID
    lat: float
    lon: float
    city: str
    access_type: str
    state: ListingState
    vehicle_limits: dict[str, Any] | None
    parking_right_type: str | None
    rental_eligibility: str | None
    listing_metadata: dict[str, Any] | None = None
    availability_windows: list[AvailabilityWindowOut]


class ListingHostDetailsOut(ListingOut):
    """A listing with the details only its host may see (such as the access instructions)."""

    access_instructions: str | None = None


class ListingSearchItem(BaseModel):
    """A listing in search results: its price for the requested time, the distance and the photos."""

    id: uuid.UUID
    lat: float
    lon: float
    city: str
    access_type: str
    package_type: PackageType
    distance_m: float
    total: Decimal
    listing_metadata: dict[str, Any] | None = None
    images: list[ListingImageOut] = Field(default_factory=list)


SlotState = Literal["free", "booked", "closed"]


class CalendarDayOut(BaseModel):
    """One local date of a listing's driver calendar. Carries no booking or personal data."""

    date: datetime.date
    day: SlotState
    night: SlotState
    day_price: Decimal | None = None
    night_price: Decimal | None = None


class ListingCalendarOut(BaseModel):
    """A listing's calendar: for each day whether the day and the night slots are free, booked or
    closed, with their prices.
    """

    listing_id: uuid.UUID
    monthly_price: Decimal | None = None
    days: list[CalendarDayOut]
