"""Durable outbox for retry-safe GIS archive batches.

Revision ID: f4c2a1d9e870
Revises: a7b8c9d0e1f2
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "f4c2a1d9e870"
down_revision: str | Sequence[str] | None = "a7b8c9d0e1f2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "gis_archive_outbox",
        sa.Column("collection_cycle_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("payload_sha256", sa.String(length=64), nullable=False),
        sa.Column("record_count", sa.Integer(), nullable=False),
        sa.Column("snapshot_count", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="pending", nullable=False),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("raw_s3_key", sa.Text(), nullable=True),
        sa.Column("raw_s3_version_id", sa.Text(), nullable=True),
        sa.Column("parquet_s3_key", sa.Text(), nullable=True),
        sa.Column("parquet_s3_version_id", sa.Text(), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("record_count >= 0", name="ck_gis_archive_record_count_nonnegative"),
        sa.CheckConstraint("snapshot_count >= 0", name="ck_gis_archive_snapshot_count_nonnegative"),
        sa.CheckConstraint("attempts >= 0", name="ck_gis_archive_attempts_nonnegative"),
        sa.CheckConstraint("status IN ('pending', 'archived')", name="ck_gis_archive_status"),
        sa.PrimaryKeyConstraint("collection_cycle_id"),
    )
    op.create_index(
        "ix_gis_archive_outbox_pending",
        "gis_archive_outbox",
        ["status", "next_attempt_at", "created_at"],
    )
    op.create_table(
        "gis_archive_watermark",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("last_collection_cycle_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("last_fetched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("archived_batch_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("archived_record_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("archived_snapshot_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("id = 1", name="ck_gis_archive_watermark_singleton"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_check_constraint(
        "ck_gis_archive_watermark_counts_nonnegative",
        "gis_archive_watermark",
        "archived_batch_count >= 0 AND archived_record_count >= 0 AND archived_snapshot_count >= 0",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_gis_archive_watermark_counts_nonnegative",
        "gis_archive_watermark",
        type_="check",
    )
    op.drop_table("gis_archive_watermark")
    op.drop_index("ix_gis_archive_outbox_pending", table_name="gis_archive_outbox")
    op.drop_table("gis_archive_outbox")
