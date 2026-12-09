"""Add idempotent collector cycle identity to occupancy samples."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "c5d6e7f8a901"
down_revision = "b7c9d1e4f602"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "occupancy_snapshots",
        sa.Column("collection_cycle_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_unique_constraint(
        "uq_snapshot_cycle_lot", "occupancy_snapshots", ["collection_cycle_id", "lot_id"]
    )


def downgrade() -> None:
    op.drop_constraint("uq_snapshot_cycle_lot", "occupancy_snapshots", type_="unique")
    op.drop_column("occupancy_snapshots", "collection_cycle_id")
