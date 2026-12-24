import uuid
from datetime import datetime

from sqlalchemy import (
    ARRAY,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from services.shared.database import Base

DEFAULT_CITY = "tel_aviv"


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String, unique=True)
    google_sub: Mapped[str] = mapped_column(String, unique=True)
    roles: Mapped[list[str]] = mapped_column(
        ARRAY(String), default=lambda: ["driver"], server_default=text("'{driver}'")
    )
    routine_consent: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SavedLocation(Base):
    __tablename__ = "saved_locations"
    __table_args__ = (
        Index(
            "ix_saved_locations_user_slot",
            "user_id",
            "slot",
            unique=True,
            postgresql_where=text("slot IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    slot: Mapped[str | None] = mapped_column(String(16), nullable=True)
    name: Mapped[str] = mapped_column(String(120))
    address: Mapped[str] = mapped_column(String(255), default="", server_default="")
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Routine(Base):
    __tablename__ = "routines"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    label: Mapped[str] = mapped_column(String)
    day_of_week: Mapped[int]
    hour: Mapped[int]
    minute: Mapped[int] = mapped_column(SmallInteger, default=0, server_default=text("0"))
    dest_lat: Mapped[float] = mapped_column(Float)
    dest_lon: Mapped[float] = mapped_column(Float)
    city: Mapped[str] = mapped_column(String, default=DEFAULT_CITY)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    origin_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    origin_lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    days_of_week: Mapped[list[int] | None] = mapped_column(ARRAY(SmallInteger), nullable=True)
    duration_minutes: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    max_budget_agorot: Mapped[int | None] = mapped_column(Integer, nullable=True)
    radius_m: Mapped[int | None] = mapped_column(Integer, nullable=True)
    parking_kind: Mapped[str | None] = mapped_column(String(16), nullable=True)


class Trip(Base):
    __tablename__ = "trips"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    dest_lat: Mapped[float] = mapped_column(Float)
    dest_lon: Mapped[float] = mapped_column(Float)
    city: Mapped[str] = mapped_column(String, default=DEFAULT_CITY)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SavedLot(Base):
    """A public lot a driver bookmarked. One row per driver and lot."""

    __tablename__ = "saved_lots"
    __table_args__ = (UniqueConstraint("user_id", "lot_id", name="uq_saved_lots_user_lot"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    lot_id: Mapped[str] = mapped_column(ForeignKey("public_lots.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
