"""Add source pinned tariff import batch audit."""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "b17c0ffee002"
down_revision = "b16c0ffee001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "tariff_import_batches",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("source_bucket", sa.String(length=255), nullable=False),
        sa.Column("source_key", sa.Text(), nullable=False),
        sa.Column("source_version_id", sa.Text(), nullable=False),
        sa.Column("source_sha256", sa.String(length=64), nullable=False),
        sa.Column("collection_cycle_id", sa.String(length=64), nullable=False),
        sa.Column("collected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("inserted_fingerprints", postgresql.JSONB(), nullable=False),
        sa.Column("state", sa.String(length=16), server_default="applied", nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("retired_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint(
            "source_bucket",
            "source_key",
            "source_version_id",
            name="uq_tariff_import_source_version",
        ),
    )


def downgrade() -> None:
    op.drop_table("tariff_import_batches")
