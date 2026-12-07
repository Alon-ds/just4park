"""Add procedure intelligence fields to appeals table.

Revision ID: a2b3c4d5e6f7
Revises: 7e3a9c5d1b2f
Create Date: 2026-12-07
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "a2b3c4d5e6f7"
down_revision: Union[str, Sequence[str], None] = "7e3a9c5d1b2f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("appeals", sa.Column("classification", postgresql.JSONB(), nullable=True))
    op.add_column("appeals", sa.Column("procedure_rule_id", sa.String(), nullable=True))
    op.add_column(
        "appeals",
        sa.Column("user_corrections", postgresql.JSONB(), server_default="{}", nullable=False),
    )
    op.add_column("appeals", sa.Column("notice_receipt_date", sa.Date(), nullable=True))
    op.add_column("appeals", sa.Column("payment_deadline", sa.Date(), nullable=True))
    op.add_column("appeals", sa.Column("issue_date", sa.Date(), nullable=True))


def downgrade() -> None:
    op.drop_column("appeals", "issue_date")
    op.drop_column("appeals", "payment_deadline")
    op.drop_column("appeals", "notice_receipt_date")
    op.drop_column("appeals", "user_corrections")
    op.drop_column("appeals", "procedure_rule_id")
    op.drop_column("appeals", "classification")
