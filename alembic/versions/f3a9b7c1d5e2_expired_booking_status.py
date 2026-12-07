"""Add an explicit terminal state for expired booking requests."""

from alembic import op

revision = "f3a9b7c1d5e2"
down_revision = "e7a10c3f5b92"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TYPE booking_status ADD VALUE IF NOT EXISTS 'expired'")


def downgrade() -> None:
    # PostgreSQL enum values cannot be removed safely after records may use them.
    pass
