"""Prevent overlapping active bookings for the same driver."""

from alembic import op

revision = "7e3a9c5d1b2f"
down_revision = "a4c2e1d8f907"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE bookings DROP CONSTRAINT bookings_no_overlap")
    op.execute(
        "ALTER TABLE bookings ADD CONSTRAINT bookings_no_overlap "
        "EXCLUDE USING gist ("
        "listing_id WITH =, tstzrange(start_at, end_at, '[)') WITH &&"
        ") WHERE (status IN ('held', 'confirmed', 'in_use'))"
    )
    op.execute(
        "ALTER TABLE bookings ADD CONSTRAINT bookings_driver_no_overlap "
        "EXCLUDE USING gist ("
        "driver_id WITH =, tstzrange(start_at, end_at, '[)') WITH &&"
        ") WHERE (status IN ('held', 'confirmed', 'in_use'))"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE bookings DROP CONSTRAINT bookings_driver_no_overlap")
    op.execute("ALTER TABLE bookings DROP CONSTRAINT bookings_no_overlap")
    op.execute(
        "ALTER TABLE bookings ADD CONSTRAINT bookings_no_overlap "
        "EXCLUDE USING gist ("
        "listing_id WITH =, tstzrange(start_at, end_at, '[)') WITH &&"
        ") WHERE (status IN ('confirmed', 'in_use'))"
    )
