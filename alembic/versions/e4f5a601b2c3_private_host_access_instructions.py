"""Store private host access instructions separately from public listing metadata."""

import sqlalchemy as sa

from alembic import op

revision = "e4f5a601b2c3"
down_revision = "d3e4f5a601b2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("listings", sa.Column("access_instructions", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("listings", "access_instructions")
