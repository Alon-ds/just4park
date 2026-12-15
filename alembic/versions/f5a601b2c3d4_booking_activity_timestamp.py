"""Add creation timestamps for booking inbox ordering."""

import sqlalchemy as sa

from alembic import op

revision = "f5a601b2c3d4"
down_revision = "e4f5a601b2c3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "bookings",
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )


def downgrade() -> None:
    op.drop_column("bookings", "created_at")
