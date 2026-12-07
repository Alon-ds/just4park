"""Add a draft state for unpublished host listings.

Existing active and paused rows are unchanged. PostgreSQL enum values cannot
be removed safely while rows may use them, so downgrade preserves this value.
"""

from alembic import op

revision = "c91d2e3f4a5b"
down_revision = "db032c178e4d"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TYPE listing_state ADD VALUE IF NOT EXISTS 'draft'")


def downgrade() -> None:
    pass
