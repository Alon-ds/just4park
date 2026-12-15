from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, Index, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from services.shared.database import Base


class GISArchiveOutbox(Base):
    """Durable transaction outbox for one complete GIS collection cycle."""

    __tablename__ = "gis_archive_outbox"
    __table_args__ = (
        Index("ix_gis_archive_outbox_pending", "status", "next_attempt_at", "created_at"),
    )

    collection_cycle_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    payload: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    payload_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    record_count: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot_count: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="pending")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    next_attempt_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    last_error: Mapped[str | None] = mapped_column(Text)
    raw_s3_key: Mapped[str | None] = mapped_column(Text)
    raw_s3_version_id: Mapped[str | None] = mapped_column(Text)
    parquet_s3_key: Mapped[str | None] = mapped_column(Text)
    parquet_s3_version_id: Mapped[str | None] = mapped_column(Text)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class GISArchiveWatermark(Base):
    """Single durable count and high-water mark for archived GIS cycles."""

    __tablename__ = "gis_archive_watermark"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    last_collection_cycle_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True))
    last_fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    archived_batch_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    archived_record_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    archived_snapshot_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default="0"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
