"""Add metadata used to display private parking listings."""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "c2d3e4f5a601"
down_revision = "b8c1d2e3f405"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("listings", sa.Column("metadata", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("listings", "metadata")
