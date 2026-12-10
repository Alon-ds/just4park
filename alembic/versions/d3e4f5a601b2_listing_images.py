"""Add private listing image metadata."""

import sqlalchemy as sa

from alembic import op

revision = "d3e4f5a601b2"
down_revision = "c2d3e4f5a601"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "listing_images",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("listing_id", sa.UUID(), nullable=False),
        sa.Column("storage_key", sa.String(length=80), nullable=False),
        sa.Column("content_type", sa.String(length=32), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("is_cover", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.ForeignKeyConstraint(["listing_id"], ["listings.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("storage_key"),
        sa.UniqueConstraint("listing_id", "position", name="uq_listing_images_position"),
    )
    op.create_index("ix_listing_images_listing_id", "listing_images", ["listing_id"])
    op.create_index(
        "uq_listing_images_cover",
        "listing_images",
        ["listing_id"],
        unique=True,
        postgresql_where=sa.text("is_cover IS TRUE"),
    )


def downgrade() -> None:
    op.drop_index("uq_listing_images_cover", table_name="listing_images")
    op.drop_index("ix_listing_images_listing_id", table_name="listing_images")
    op.drop_table("listing_images")
