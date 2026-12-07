"""Add host-approved booking request states."""

from alembic import op

revision = "c4d5e6f7a8b9"
down_revision = "a1b2c3d4e5f6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TYPE booking_status ADD VALUE IF NOT EXISTS 'pending'")
    op.execute("ALTER TYPE booking_status ADD VALUE IF NOT EXISTS 'declined'")


def downgrade() -> None:
    # PostgreSQL enum labels cannot be removed safely while historical rows may use them.
    pass
