"""Add a separate encrypted table for appeal supporting documents.

Revision ID: a7b8c9d0e1f2
Revises: d6e7f8a901b2
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a7b8c9d0e1f2"
down_revision: str | Sequence[str] | None = "d6e7f8a901b2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "appeal_evidence_documents",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("appeal_id", sa.UUID(), nullable=False),
        sa.Column("content_type", sa.String(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(), nullable=False),
        sa.Column("ciphertext", sa.LargeBinary(), nullable=True),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("purge_after", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["appeal_id"], ["appeals.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_appeal_evidence_documents_appeal_id"),
        "appeal_evidence_documents",
        ["appeal_id"],
    )
    op.create_index(
        op.f("ix_appeal_evidence_documents_purge_after"),
        "appeal_evidence_documents",
        ["purge_after"],
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_appeal_evidence_documents_purge_after"), table_name="appeal_evidence_documents"
    )
    op.drop_index(
        op.f("ix_appeal_evidence_documents_appeal_id"), table_name="appeal_evidence_documents"
    )
    op.drop_table("appeal_evidence_documents")
