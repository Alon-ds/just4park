"""Add persistent, versioned parking tariff evidence."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "a8f1d3c6e902"
down_revision = "7e3a9c5d1b2f"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "parking_operators",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("website_url", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "parking_tariffs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "lot_id",
            sa.String(),
            sa.ForeignKey("public_lots.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "operator_id",
            sa.String(length=64),
            sa.ForeignKey("parking_operators.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("source_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("source_name", sa.String(length=255), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("raw_source_text", sa.Text(), nullable=False),
        sa.Column("collected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("effective_from", sa.Date(), nullable=True),
        sa.Column("effective_until", sa.Date(), nullable=True),
        sa.Column("verification_status", sa.String(length=16), nullable=False),
        sa.Column("rules", postgresql.JSONB(), nullable=False),
        sa.Column("discount_conditions", postgresql.JSONB(), nullable=False),
        sa.UniqueConstraint("lot_id", "version", name="uq_parking_tariffs_lot_version"),
        sa.UniqueConstraint(
            "lot_id", "source_fingerprint", name="uq_parking_tariffs_lot_fingerprint"
        ),
        sa.CheckConstraint(
            "effective_until IS NULL OR effective_from IS NULL OR effective_until >= effective_from",
            name="ck_parking_tariffs_effective_range",
        ),
        sa.CheckConstraint(
            "verification_status IN ('unverified', 'verified', 'retired')",
            name="ck_parking_tariffs_verification_status",
        ),
    )
    op.create_index(
        "ix_parking_tariffs_lookup",
        "parking_tariffs",
        ["lot_id", "verification_status", "effective_from", "effective_until"],
    )


def downgrade() -> None:
    op.drop_index("ix_parking_tariffs_lookup", table_name="parking_tariffs")
    op.drop_table("parking_tariffs")
    op.drop_table("parking_operators")
