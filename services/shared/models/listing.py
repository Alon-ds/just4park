import enum
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, DateTime, Enum, Float, ForeignKey, Numeric, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from services.shared.database import Base
from services.shared.models._enums import enum_values
from services.shared.models.user import DEFAULT_CITY


class ListingState(enum.StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    PAUSED = "paused"


class PackageType(enum.StrEnum):
    HOURLY = "hourly"
    DAILY = "daily"
    NIGHTLY = "nightly"
    MONTHLY = "monthly"


class Listing(Base):
    __tablename__ = "listings"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    host_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    city: Mapped[str] = mapped_column(String, default=DEFAULT_CITY, index=True)
    access_type: Mapped[str] = mapped_column(String)
    state: Mapped[ListingState] = mapped_column(
        Enum(ListingState, name="listing_state", values_callable=enum_values),
        default=ListingState.DRAFT,
    )
    vehicle_limits: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)
    parking_right_type: Mapped[str | None] = mapped_column(String, default=None)
    rental_eligibility: Mapped[str | None] = mapped_column(String, default=None)
    listing_metadata: Mapped[dict[str, Any] | None] = mapped_column("metadata", JSONB, default=None)


class AvailabilityWindow(Base):
    __tablename__ = "availability_windows"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    listing_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("listings.id"), index=True)
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    package_type: Mapped[PackageType] = mapped_column(
        Enum(PackageType, name="package_type", values_callable=enum_values)
    )
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
