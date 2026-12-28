"""Audit batches for reversible, source-pinned GIS tariff imports."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from services.shared.database import Base


class TariffImportBatch(Base):
    """A record of a tariff import from one version of one S3 file: where it came from, its
    checksum, the fingerprints it inserted, and its state. The same file version can be imported
    only once.
    """

    __tablename__ = "tariff_import_batches"
    __table_args__ = (
        UniqueConstraint(
            "source_bucket",
            "source_key",
            "source_version_id",
            name="uq_tariff_import_source_version",
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    source_bucket: Mapped[str] = mapped_column(String(255), nullable=False)
    source_key: Mapped[str] = mapped_column(Text, nullable=False)
    source_version_id: Mapped[str] = mapped_column(Text, nullable=False)
    source_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    collection_cycle_id: Mapped[str] = mapped_column(String(64), nullable=False)
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    inserted_fingerprints: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False, server_default="applied")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
