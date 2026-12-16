"""Drivers can bookmark public lots."""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "d4e5f6071829"
down_revision = "c3d4e5f60718"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "saved_lots",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("lot_id", sa.String(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["lot_id"], ["public_lots.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("user_id", "lot_id", name="uq_saved_lots_user_lot"),
    )
    op.create_index("ix_saved_lots_user_id", "saved_lots", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_saved_lots_user_id", table_name="saved_lots")
    op.drop_table("saved_lots")
