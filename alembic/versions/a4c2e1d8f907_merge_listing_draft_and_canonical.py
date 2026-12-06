"""Merge the listing draft and canonical migration branches.

Revision ID: a4c2e1d8f907
Revises: c91d2e3f4a5b, db032c178e4d
"""

from collections.abc import Sequence

revision: str = "a4c2e1d8f907"
down_revision: str | Sequence[str] | None = ("c91d2e3f4a5b", "db032c178e4d")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
