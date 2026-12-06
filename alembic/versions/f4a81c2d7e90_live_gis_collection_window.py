"""Enforce one new live GIS snapshot per lot and UTC ten-minute window.

Legacy snapshots retain a null collection window and are not modified.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "f4a81c2d7e90"
down_revision: str | Sequence[str] | None = "a4c2e1d8f907"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "occupancy_snapshots",
        sa.Column("collection_window_start", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "uq_occupancy_live_lot_collection_window",
        "occupancy_snapshots",
        ["lot_id", "collection_window_start"],
        unique=True,
        postgresql_where=sa.text("source = 'live' AND collection_window_start IS NOT NULL"),
    )


def downgrade() -> None:
    bind = op.get_bind()
    count = bind.scalar(
        sa.text(
            "SELECT COUNT(*) FROM occupancy_snapshots " "WHERE collection_window_start IS NOT NULL"
        )
    )
    if count:
        raise RuntimeError("Cannot remove collection windows while observations use them")
    op.drop_index("uq_occupancy_live_lot_collection_window", table_name="occupancy_snapshots")
    op.drop_column("occupancy_snapshots", "collection_window_start")
