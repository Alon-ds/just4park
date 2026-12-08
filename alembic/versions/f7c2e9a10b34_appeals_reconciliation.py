"""Reconcile appeal classification and procedure persistence.

Revision ID: f7c2e9a10b34
Revises: a4c2e1d8f907
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision: str = "f7c2e9a10b34"
down_revision: str | Sequence[str] | None = "a4c2e1d8f907"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add nullable fields and reuse any already-present corrections column."""
    existing = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("appeals")}
    additions = (
        ("original_fields", JSONB()),
        ("fine_type", sa.String(length=30)),
        ("classification_status", sa.String(length=30)),
        ("classification_method", sa.String(length=20)),
        ("classification_evidence", JSONB()),
        ("classification_conflicts", JSONB()),
        ("authority_key", sa.String(length=50)),
        ("authority_resolution_status", sa.String(length=30)),
        ("classified_at", sa.DateTime(timezone=True)),
        ("user_confirmed_at", sa.DateTime(timezone=True)),
        ("user_corrections", JSONB()),
        ("knowledge_base_version", sa.String(length=50)),
        ("procedure_rule_id", sa.String(length=100)),
        ("procedure_version", sa.String(length=100)),
        ("legal_source_version", sa.String(length=50)),
        ("processing_status", sa.String(length=30)),
    )
    for name, column_type in additions:
        if name not in existing:
            op.add_column("appeals", sa.Column(name, column_type, nullable=True))
            existing.add(name)
    draft_columns = {
        column["name"] for column in sa.inspect(op.get_bind()).get_columns("appeal_drafts")
    }
    if "is_obsolete" not in draft_columns:
        op.add_column(
            "appeal_drafts",
            sa.Column("is_obsolete", sa.Boolean(), nullable=False, server_default=sa.false()),
        )


def downgrade() -> None:
    """Keep user corrections and appeal history intact on downgrade."""
