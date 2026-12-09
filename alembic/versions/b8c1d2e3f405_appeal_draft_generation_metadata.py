"""Persist appeal draft generation provenance."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "b8c1d2e3f405"
down_revision = "f4c2a1d9e870"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "appeal_drafts",
        sa.Column(
            "generation_metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("appeal_drafts", "generation_metadata")
