import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import AfterValidator, AwareDatetime, BaseModel, Field, model_validator


def _to_utc(value: datetime) -> datetime:
    """Convert a datetime to UTC; a datetime without a time zone is taken as UTC."""
    return value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)


# Output datetimes are always UTC, whatever offset the client used.
UTCDatetime = Annotated[datetime, AfterValidator(_to_utc)]


class QuoteCreate(BaseModel):
    """Request body to get a price offer for a listing between a start and an end time."""

    listing_id: uuid.UUID
    start_at: AwareDatetime
    end_at: AwareDatetime

    @model_validator(mode="after")
    def _end_after_start(self) -> Self:
        """Check that the end time is after the start time."""
        if self.end_at <= self.start_at:
            raise ValueError("end_at must be after start_at")
        return self


class QuoteOut(BaseModel):
    """A price offer in a response, with its total and its expiry."""

    id: uuid.UUID
    listing_id: uuid.UUID
    start_at: UTCDatetime
    end_at: UTCDatetime
    total: Decimal
    expires_at: UTCDatetime


class BookingCreate(BaseModel):
    """Request body to book from a quote, with a key that makes a retry safe."""

    quote_id: uuid.UUID
    idempotency_key: str = Field(min_length=1, max_length=200)


class BookingOut(BaseModel):
    """A booking in a response: its status, times, total and the navigation point."""

    id: uuid.UUID
    listing_id: uuid.UUID
    start_at: UTCDatetime
    end_at: UTCDatetime
    status: str
    payment_status: str
    nav_lat: float
    nav_lon: float
    total: Decimal
    created_at: UTCDatetime | None
    booking_group_id: uuid.UUID | None = None


class BookingRequestCreate(BookingCreate):
    """Request body to ask a host to approve a booking (same fields as a booking)."""

    pass


class SlotRangeBookingCreate(BaseModel):
    """Book the same day or night slot on every date from start_date to end_date inclusive."""

    listing_id: uuid.UUID
    slot: Literal["day", "night"]
    start_date: date
    end_date: date
    idempotency_key: str = Field(min_length=1, max_length=150)


class SlotRangeBookingOut(BaseModel):
    """Result of booking a day or night slot over a date range: how many days or nights and the
    total.
    """

    booking_group_id: uuid.UUID
    listing_id: uuid.UUID
    slot: Literal["day", "night"]
    start_date: date
    end_date: date
    nights_or_days: int
    total: Decimal
    bookings: list[BookingOut]
