"""Preserve unknown creation time for known historical bookings.

The values created by the previous migration are not observed booking events.
When a known booking exists, its prior value is recorded in a private rollback
table and the value is cleared. Fresh CI databases do not contain those
historical rows, so this migration is intentionally data-presence aware: it is
valid for zero, one, or both rows to exist. Existing rows are never overwritten
and an already-created rollback record is never duplicated.
"""

import sqlalchemy as sa
import uuid
from alembic import op

revision = "b16c0ffee001"
down_revision = "f5a601b2c3d4"
branch_labels = None
depends_on = None

HISTORICAL_BOOKING_IDS = (
    "d1c4ac1e-ada6-4dbc-8b4f-c668c45c714d",
    "fb115b59-0e57-4d33-bea1-56d489c5088c",
)
_HISTORICAL_UUIDS = tuple(uuid.UUID(value) for value in HISTORICAL_BOOKING_IDS)


def upgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(
        sa.text(
            "SELECT id, created_at FROM bookings "
            "WHERE id = ANY(:ids) AND created_at IS NOT NULL ORDER BY id"
        ),
        {"ids": list(_HISTORICAL_UUIDS)},
    ).all()

    op.create_table(
        "_b16_booking_created_at_rollback",
        sa.Column("booking_id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("previous_created_at", sa.DateTime(timezone=True), nullable=False),
        if_not_exists=True,
    )
    if rows:
        bind.execute(
            sa.text(
                "INSERT INTO _b16_booking_created_at_rollback (booking_id, previous_created_at) "
                "VALUES (:booking_id, :previous_created_at) ON CONFLICT (booking_id) DO NOTHING"
            ),
            [
                {"booking_id": row.id, "previous_created_at": row.created_at}
                for row in rows
            ],
        )
    op.alter_column("bookings", "created_at", existing_type=sa.DateTime(timezone=True), nullable=True)
    if rows:
        bind.execute(
            sa.text(
                "UPDATE bookings SET created_at = NULL "
                "FROM _b16_booking_created_at_rollback AS audit "
                "WHERE bookings.id = audit.booking_id "
                "AND bookings.created_at = audit.previous_created_at"
            )
        )


def downgrade() -> None:
    bind = op.get_bind()
    missing = bind.execute(
        sa.text(
            "SELECT count(*) FROM _b16_booking_created_at_rollback AS audit "
            "LEFT JOIN bookings ON bookings.id = audit.booking_id "
            "WHERE bookings.id IS NULL OR bookings.created_at IS NOT NULL"
        )
    ).scalar_one()
    # Fail closed if any migrated row has since acquired a new timestamp.
    if missing:
        raise RuntimeError("Cannot downgrade: an affected booking now has a non-NULL created_at")
    audit_ids = {
        str(row.booking_id)
        for row in bind.execute(
            sa.text("SELECT booking_id FROM _b16_booking_created_at_rollback")
        ).all()
    }
    unexpected_ids = audit_ids.difference(HISTORICAL_BOOKING_IDS)
    if unexpected_ids:
        raise RuntimeError("Cannot downgrade: rollback audit contains unexpected booking IDs")
    bind.execute(
        sa.text(
            "UPDATE bookings SET created_at = audit.previous_created_at "
            "FROM _b16_booking_created_at_rollback AS audit "
            "WHERE bookings.id = audit.booking_id AND bookings.created_at IS NULL"
        )
    )
    remaining_nulls = bind.execute(
        sa.text("SELECT count(*) FROM bookings WHERE created_at IS NULL")
    ).scalar_one()
    if remaining_nulls:
        raise RuntimeError("Cannot downgrade: unrelated bookings have NULL created_at")
    op.alter_column("bookings", "created_at", existing_type=sa.DateTime(timezone=True), nullable=False)
    op.drop_table("_b16_booking_created_at_rollback")
