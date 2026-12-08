"""Add the monthly listing package type."""

import sqlalchemy as sa

from alembic import op

revision = "b7c9d1e4f602"
down_revision = "a8f1d3c6e902"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TYPE package_type ADD VALUE IF NOT EXISTS 'monthly'")


def downgrade() -> None:
    bind = op.get_bind()
    monthly_windows = bind.execute(
        sa.text("SELECT count(*) FROM availability_windows WHERE package_type::text = 'monthly'")
    ).scalar_one()
    if monthly_windows:
        raise RuntimeError("Cannot downgrade while monthly availability windows exist")

    op.execute("CREATE TYPE package_type_without_monthly AS ENUM ('hourly', 'daily', 'nightly')")
    op.execute(
        "ALTER TABLE availability_windows ALTER COLUMN package_type "
        "TYPE package_type_without_monthly USING package_type::text::package_type_without_monthly"
    )
    op.execute("DROP TYPE package_type")
    op.execute("ALTER TYPE package_type_without_monthly RENAME TO package_type")
