import re
import uuid
from typing import Annotated, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

_HHMM = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
_VALID_PARKING_KINDS = {"public", "private", "both"}
_VALID_SLOTS = {"home", "work"}


class UserOut(BaseModel):
    """The signed-in user in a response: id, email and roles."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    roles: list[str]


# ---------------------------------------------------------------------------
# Saved locations
# ---------------------------------------------------------------------------


class SavedLocationCreate(BaseModel):
    """Request body to save a place: an optional slot (home or work), a name, an address and a
    position.
    """

    slot: str | None = None  # "home" | "work" | None for custom
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    address: Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)] = ""
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)

    @field_validator("slot")
    @classmethod
    def _check_slot(cls, v: str | None) -> str | None:
        """Check that the slot is home, work or empty."""
        if v is not None and v not in _VALID_SLOTS:
            raise ValueError("slot must be 'home', 'work' or null")
        return v


class SavedLocationOut(BaseModel):
    """A saved place in a response."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    slot: str | None
    name: str
    address: str
    lat: float
    lon: float


# ---------------------------------------------------------------------------
# Routines
# ---------------------------------------------------------------------------


class RoutineCreate(BaseModel):
    """Request body for a recurring trip: the destination, the days and departure time, an optional
    origin, and the preferences (duration, budget, radius, parking kind).
    """

    destination_lat: float = Field(ge=-90, le=90)
    destination_lon: float = Field(ge=-180, le=180)
    day_of_week: int = Field(ge=0, le=6)
    departure_time: str
    label: str = ""
    # v2 fields — all optional so existing callers keep working
    origin_lat: float | None = Field(default=None, ge=-90, le=90)
    origin_lon: float | None = Field(default=None, ge=-180, le=180)
    days_of_week: list[int] | None = Field(default=None)
    duration_minutes: int | None = Field(default=None, ge=1, le=1440)
    max_budget_agorot: int | None = Field(default=None, ge=0)
    radius_m: int | None = Field(default=None, ge=100, le=5000)  # Search V2 limit
    parking_kind: str | None = Field(default=None)
    enabled: bool = True

    @field_validator("departure_time")
    @classmethod
    def _check_time(cls, v: str) -> str:
        """Check that the departure time is HH:MM in 24 hours."""
        if not _HHMM.match(v):
            raise ValueError("departure_time must be HH:MM (24h)")
        return v

    @field_validator("days_of_week")
    @classmethod
    def _check_days(cls, v: list[int] | None) -> list[int] | None:
        """Check that the weekdays are 0 to 6 and not empty; they are sorted and made unique."""
        if v is not None:
            if not v:
                raise ValueError("days_of_week must not be empty when provided")
            for d in v:
                if not (0 <= d <= 6):
                    raise ValueError("days_of_week values must be 0–6")
            return sorted(set(v))
        return v

    @field_validator("parking_kind")
    @classmethod
    def _check_kind(cls, v: str | None) -> str | None:
        """Check that the parking kind is public, private or both."""
        if v is not None and v not in _VALID_PARKING_KINDS:
            raise ValueError("parking_kind must be 'public', 'private' or 'both'")
        return v

    @model_validator(mode="after")
    def _check_origin_pair(self) -> Self:
        """Check that the origin latitude and longitude are given together."""
        sent = {"origin_lat", "origin_lon"} & self.model_fields_set
        if len(sent) == 1 or (self.origin_lat is None) != (self.origin_lon is None):
            raise ValueError("origin_lat and origin_lon must be provided together")
        return self


class RoutineOut(BaseModel):
    """A routine in a response."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    label: str
    destination_lat: float
    destination_lon: float
    day_of_week: int
    departure_time: str
    city: str
    enabled: bool
    origin_lat: float | None
    origin_lon: float | None
    days_of_week: list[int] | None
    duration_minutes: int | None
    max_budget_agorot: int | None
    radius_m: int | None
    parking_kind: str | None
