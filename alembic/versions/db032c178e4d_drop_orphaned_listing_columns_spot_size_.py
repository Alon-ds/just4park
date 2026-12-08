"""drop orphaned listing columns spot_size and address

Revision ID: db032c178e4d
Revises: f3a9b7c1d5e2
Create Date: 2026-12-04 23:11:33.665559

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "db032c178e4d"
down_revision: str | Sequence[str] | None = "f3a9b7c1d5e2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_column("listings", "spot_size", if_exists=True)
    op.drop_column("listings", "address", if_exists=True)


def downgrade() -> None:
    op.add_column("listings", sa.Column("address", sa.TEXT(), nullable=True))
    op.add_column("listings", sa.Column("spot_size", sa.VARCHAR(), nullable=True))
