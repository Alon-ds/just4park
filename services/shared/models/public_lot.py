import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from services.shared.database import Base
from services.shared.models._enums import enum_values
from services.shared.models.user import DEFAULT_CITY


class LotStatus(enum.StrEnum):
    AVAILABLE = "AVAILABLE"
    LIMITED = "LIMITED"
    FULL = "FULL"
    CLOSED = "CLOSED"
    UNKNOWN = "UNKNOWN"


class PublicLot(Base):
    __tablename__ = "public_lots"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    source_id: Mapped[str] = mapped_column(String, index=True)
    name: Mapped[str] = mapped_column(String)
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    status: Mapped[LotStatus] = mapped_column(
        Enum(LotStatus, name="lot_status"), default=LotStatus.UNKNOWN
    )
    city: Mapped[str] = mapped_column(String, default=DEFAULT_CITY, index=True)
    tariff_day: Mapped[float | None] = mapped_column(Float, default=None)
    tariff_night: Mapped[float | None] = mapped_column(Float, default=None)
    # Gate-camera counting (cv-edge-service). When cv_enabled, occupied_count is the running
    # count of cars inside and the GIS poll no longer overwrites this lot's status.
    cv_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    capacity: Mapped[int | None] = mapped_column(Integer, default=None)
    occupied_count: Mapped[int | None] = mapped_column(Integer, default=None)
    # Gate operations require a specifically assigned user; hosting alone grants no access.
    gate_operator_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    address: Mapped[str | None] = mapped_column(String, default=None)
    tariff_daily: Mapped[float | None] = mapped_column(Float, default=None)
    tariff_notes: Mapped[str | None] = mapped_column(Text, default=None)
    opening_hours: Mapped[str | None] = mapped_column(String, default=None)
    tariff_day_text: Mapped[str | None] = mapped_column(Text, default=None)
    tariff_night_text: Mapped[str | None] = mapped_column(Text, default=None)
    tariff_daily_text: Mapped[str | None] = mapped_column(Text, default=None)


class OccupancySnapshot(Base):
    __tablename__ = "occupancy_snapshots"
    __table_args__ = (
        Index(
            "uq_occupancy_live_lot_collection_window",
            "lot_id",
            "collection_window_start",
            unique=True,
            postgresql_where=text("source = 'live' AND collection_window_start IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    lot_id: Mapped[str] = mapped_column(ForeignKey("public_lots.id"), index=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    collection_window_start: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    status: Mapped[LotStatus] = mapped_column(Enum(LotStatus, name="lot_status"))
    confidence: Mapped[float] = mapped_column(Float, default=1.0)
    source: Mapped[str] = mapped_column(String)
    # Only counted sources (cv) know the exact number of free spots.
    free_spots: Mapped[int | None] = mapped_column(Integer, default=None)


class GateEventType(enum.StrEnum):
    ENTERED = "entered"
    EXITED = "exited"


class GateEvent(Base):
    """A vehicle crossing a lot's gate line, as reported by the cv-edge-service.

    The id is chosen by the sender, so a retried POST is applied once.
    """

    __tablename__ = "gate_events"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    lot_id: Mapped[str] = mapped_column(ForeignKey("public_lots.id"), index=True)
    type: Mapped[GateEventType] = mapped_column(
        Enum(GateEventType, name="gate_event_type", values_callable=enum_values)
    )
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    confidence: Mapped[float] = mapped_column(Float)
    # Count after this event was applied (clamped to [0, capacity]).
    occupied_after: Mapped[int] = mapped_column(Integer)


class LotStat(Base):
    """Average occupancy per lot, weekday (Mon=0) and hour; keys are Asia/Jerusalem local time."""

    __tablename__ = "lot_stats"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    lot_id: Mapped[str] = mapped_column(ForeignKey("public_lots.id"), index=True)
    day_of_week: Mapped[int]
    hour: Mapped[int]
    avg_occupancy: Mapped[float] = mapped_column(Float)
    sample_count: Mapped[int] = mapped_column(default=0)
