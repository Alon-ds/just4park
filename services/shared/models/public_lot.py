import enum
import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from services.shared.database import Base
from services.shared.models._enums import enum_values
from services.shared.models.user import DEFAULT_CITY


class LotStatus(enum.StrEnum):
    """How full a public lot is: AVAILABLE, LIMITED, FULL, CLOSED or UNKNOWN."""

    AVAILABLE = "AVAILABLE"
    LIMITED = "LIMITED"
    FULL = "FULL"
    CLOSED = "CLOSED"
    UNKNOWN = "UNKNOWN"


class PublicLot(Base):
    """A public parking lot (from the municipal GIS data): position, address, capacity, opening
    hours, published tariffs, and whether camera counting is enabled.
    """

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


class ParkingOperator(Base):
    """Stable identity for a parking operator whose tariffs are recorded."""

    __tablename__ = "parking_operators"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    website_url: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ParkingTariff(Base):
    """Immutable, source-backed tariff version associated with one stable lot ID."""

    __tablename__ = "parking_tariffs"
    __table_args__ = (
        UniqueConstraint("lot_id", "version"),
        UniqueConstraint("lot_id", "source_fingerprint"),
        CheckConstraint(
            "effective_until IS NULL OR effective_from IS NULL OR effective_until >= effective_from",
            name="ck_parking_tariffs_effective_range",
        ),
        CheckConstraint(
            "verification_status IN ('unverified', 'verified', 'retired')",
            name="ck_parking_tariffs_verification_status",
        ),
        Index(
            "ix_parking_tariffs_lookup",
            "lot_id",
            "verification_status",
            "effective_from",
            "effective_until",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    lot_id: Mapped[str] = mapped_column(
        ForeignKey("public_lots.id", ondelete="RESTRICT"), nullable=False
    )
    operator_id: Mapped[str | None] = mapped_column(
        ForeignKey("parking_operators.id", ondelete="RESTRICT")
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    source_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    source_name: Mapped[str] = mapped_column(String(255), nullable=False)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    raw_source_text: Mapped[str] = mapped_column(Text, nullable=False)
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    effective_from: Mapped[date | None] = mapped_column(Date)
    effective_until: Mapped[date | None] = mapped_column(Date)
    verification_status: Mapped[str] = mapped_column(String(16), nullable=False)
    rules: Mapped[list[dict[str, object]]] = mapped_column(JSONB, nullable=False)
    discount_conditions: Mapped[list[dict[str, object]]] = mapped_column(
        JSONB, nullable=False, default=list
    )


class OccupancySnapshot(Base):
    """A reading of a lot's status at a time: its status, confidence, source, free spots and the
    collection cycle it came from. There is one per lot per cycle.
    """

    __tablename__ = "occupancy_snapshots"
    __table_args__ = (
        UniqueConstraint("collection_cycle_id", "lot_id", name="uq_snapshot_cycle_lot"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    lot_id: Mapped[str] = mapped_column(ForeignKey("public_lots.id"), index=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[LotStatus] = mapped_column(Enum(LotStatus, name="lot_status"))
    confidence: Mapped[float] = mapped_column(Float, default=1.0)
    source: Mapped[str] = mapped_column(String)
    # Only counted sources (cv) know the exact number of free spots.
    free_spots: Mapped[int | None] = mapped_column(Integer, default=None)
    # One provider sample per lot and scheduled collector cycle. Nullable for legacy/manual rows.
    collection_cycle_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class GateEventType(enum.StrEnum):
    """Direction of a car at the gate: entered or exited."""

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
