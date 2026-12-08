"""saved_locations table and routine v2 columns

Revision ID: b1c2d3e4f5a6
Revises: a7c6d3e9f012
Create Date: 2026-12-03 07:00:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY, UUID

revision: str = "b1c2d3e4f5a6"
down_revision: Union[str, Sequence[str], None] = "a7c6d3e9f012"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # --- saved_locations table ---
    op.create_table(
        "saved_locations",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False, index=True),
        sa.Column("slot", sa.String(16), nullable=True),   # "home" | "work" | NULL for custom
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("address", sa.String(255), nullable=False, server_default=""),
        sa.Column("lat", sa.Float, nullable=False),
        sa.Column("lon", sa.Float, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    # unique constraint: at most one home and one work per user
    op.create_index(
        "ix_saved_locations_user_slot",
        "saved_locations",
        ["user_id", "slot"],
        unique=True,
        postgresql_where=sa.text("slot IS NOT NULL"),
    )

    # --- routines v2 columns (all nullable / with server defaults for backward compat) ---
    op.add_column("routines", sa.Column("enabled", sa.Boolean, nullable=False, server_default="true"))
    op.add_column("routines", sa.Column("origin_lat", sa.Float, nullable=True))
    op.add_column("routines", sa.Column("origin_lon", sa.Float, nullable=True))
    op.add_column("routines", sa.Column(
        "days_of_week",
        ARRAY(sa.SmallInteger),
        nullable=True,
    ))
    op.add_column("routines", sa.Column("duration_minutes", sa.SmallInteger, nullable=True))
    op.add_column("routines", sa.Column("max_budget_agorot", sa.Integer, nullable=True))
    op.add_column("routines", sa.Column("radius_m", sa.Integer, nullable=True))
    op.add_column("routines", sa.Column("parking_kind", sa.String(16), nullable=True))


def downgrade() -> None:
    op.drop_column("routines", "parking_kind")
    op.drop_column("routines", "radius_m")
    op.drop_column("routines", "max_budget_agorot")
    op.drop_column("routines", "duration_minutes")
    op.drop_column("routines", "days_of_week")
    op.drop_column("routines", "origin_lon")
    op.drop_column("routines", "origin_lat")
    op.drop_column("routines", "enabled")
    op.drop_index("ix_saved_locations_user_slot", table_name="saved_locations")
    op.drop_table("saved_locations")
