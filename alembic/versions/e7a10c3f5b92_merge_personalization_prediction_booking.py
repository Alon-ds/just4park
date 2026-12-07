"""Merge personalization, prediction, and booking migration branches."""

from typing import Sequence, Union

from alembic import op

revision: str = "e7a10c3f5b92"
down_revision: Union[str, Sequence[str], None] = (
    "b1c2d3e4f5a6",
    "b8d7e4f90123",
    "c4d5e6f7a8b9",
)
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
