import enum
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Column, DateTime, Enum, ForeignKey, Numeric, String, Table, func, text
from sqlalchemy.dialects.postgresql import UUID, ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column

from services.shared.database import Base
from services.shared.models._enums import enum_values


class BookingStatus(enum.StrEnum):
    """Where a booking is in its life: quoted, pending (waiting for the host), held, confirmed, in
    use, completed, cancelled, declined, expired or disputed.
    """

    QUOTED = "quoted"
    PENDING = "pending"
    HELD = "held"
    CONFIRMED = "confirmed"
    IN_USE = "in_use"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    DECLINED = "declined"
    EXPIRED = "expired"
    DISPUTED = "disputed"


class PaymentStatus(enum.StrEnum):
    """State of a payment: pending, paid, refunded or failed."""

    PENDING = "pending"
    PAID = "paid"
    REFUNDED = "refunded"
    FAILED = "failed"


BOOKING_NO_OVERLAP = "bookings_no_overlap"
BOOKING_DRIVER_NO_OVERLAP = "bookings_driver_no_overlap"

# Migration-managed provenance table: keep it represented in metadata so
# schema comparison cannot mistake its contents for an obsolete table.
booking_created_at_rollback = Table(
    "_b16_booking_created_at_rollback",
    Base.metadata,
    Column("booking_id", UUID(as_uuid=True), primary_key=True),
    Column("previous_created_at", DateTime(timezone=True), nullable=False),
)


class Quote(Base):
    """A price offer to a driver for a listing and a time range, valid until it expires."""

    __tablename__ = "quotes"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    listing_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("listings.id"), index=True)
    driver_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    total: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    rate_version: Mapped[str] = mapped_column(String)


class Booking(Base):
    """Reserves the half-open interval [start_at, end_at)."""

    __tablename__ = "bookings"
    # DB-level guarantee: no two active bookings of one listing may overlap (needs btree_gist).
    __table_args__ = (
        ExcludeConstraint(
            ("listing_id", "="),
            (text("tstzrange(start_at, end_at, '[)')"), "&&"),
            name=BOOKING_NO_OVERLAP,
            using="gist",
            where=text("status IN ('held', 'confirmed', 'in_use')"),
        ),
        ExcludeConstraint(
            ("driver_id", "="),
            (text("tstzrange(start_at, end_at, '[)')"), "&&"),
            name=BOOKING_DRIVER_NO_OVERLAP,
            using="gist",
            where=text("status IN ('held', 'confirmed', 'in_use')"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    listing_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("listings.id"), index=True)
    driver_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[BookingStatus] = mapped_column(
        Enum(BookingStatus, name="booking_status", values_callable=enum_values),
        default=BookingStatus.QUOTED,
    )
    idempotency_key: Mapped[str] = mapped_column(String, unique=True)
    quote_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("quotes.id"), index=True, default=None
    )
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=True
    )
    # Shared by the per-slot bookings of one driver-calendar range booking; None otherwise.
    booking_group_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), index=True, nullable=True, default=None
    )


class Payment(Base):
    """A payment for a booking: amount, status and provider (a mock provider for now)."""

    __tablename__ = "payments"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    booking_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bookings.id"), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    status: Mapped[PaymentStatus] = mapped_column(
        Enum(PaymentStatus, name="payment_status", values_callable=enum_values),
        default=PaymentStatus.PENDING,
    )
    provider: Mapped[str] = mapped_column(String, default="mock")


class ParkingOutcome(Base):
    """How a trip or booking ended (the outcome and when it was recorded)."""

    __tablename__ = "parking_outcomes"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    booking_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("bookings.id"), index=True, default=None
    )
    trip_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("trips.id"), index=True, default=None
    )
    outcome: Mapped[str] = mapped_column(String)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
