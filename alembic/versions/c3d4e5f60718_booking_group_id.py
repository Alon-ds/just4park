"""Group per-slot bookings created together by a driver calendar range booking."""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "c3d4e5f60718"
down_revision = "b17c0ffee002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "bookings",
        sa.Column("booking_group_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_index("ix_bookings_booking_group_id", "bookings", ["booking_group_id"])


def downgrade() -> None:
    op.drop_index("ix_bookings_booking_group_id", table_name="bookings")
    op.drop_column("bookings", "booking_group_id")
