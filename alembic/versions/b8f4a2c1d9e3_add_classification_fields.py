"""Add classification and authority fields to appeals

Revision ID: b8f4a2c1d9e3
Revises: a4c2e1d8f907
Create Date: 2026-12-07
"""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "b8f4a2c1d9e3"
down_revision = "a4c2e1d8f907"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("appeals", sa.Column("fine_type", sa.String(30), nullable=True))
    op.add_column("appeals", sa.Column("classification_status", sa.String(30), nullable=True))
    op.add_column("appeals", sa.Column("classification_method", sa.String(20), nullable=True))
    op.add_column("appeals", sa.Column("classification_evidence", JSONB, nullable=True))
    op.add_column("appeals", sa.Column("classification_conflicts", JSONB, nullable=True))
    op.add_column("appeals", sa.Column("authority_key", sa.String(50), nullable=True))
    op.add_column("appeals", sa.Column("authority_resolution_status", sa.String(30), nullable=True))
    op.add_column(
        "appeals",
        sa.Column("classified_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "appeals",
        sa.Column("user_confirmed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column("appeals", sa.Column("user_corrections", JSONB, nullable=True))
    op.add_column("appeals", sa.Column("knowledge_base_version", sa.String(50), nullable=True))


def downgrade() -> None:
    op.drop_column("appeals", "knowledge_base_version")
    op.drop_column("appeals", "user_corrections")
    op.drop_column("appeals", "user_confirmed_at")
    op.drop_column("appeals", "classified_at")
    op.drop_column("appeals", "authority_resolution_status")
    op.drop_column("appeals", "authority_key")
    op.drop_column("appeals", "classification_conflicts")
    op.drop_column("appeals", "classification_evidence")
    op.drop_column("appeals", "classification_method")
    op.drop_column("appeals", "classification_status")
    op.drop_column("appeals", "fine_type")
