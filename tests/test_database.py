import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from services.shared.models import (
    Booking,
    BookingStatus,
    Listing,
    ListingState,
    LotStatus,
    PublicLot,
    User,
)


async def test_session_creates_and_rolls_back(db_session: AsyncSession) -> None:
    db_session.add(User(email="a@example.com", google_sub="sub-a"))
    await db_session.flush()
    rows = (await db_session.execute(select(User))).scalars().all()
    assert len(rows) == 1
    assert rows[0].roles == ["driver"]
    assert rows[0].routine_consent is False

    await db_session.rollback()
    assert (await db_session.execute(select(User))).scalars().all() == []


async def test_public_lot_defaults(db_session: AsyncSession) -> None:
    db_session.add(PublicLot(id="lot-1", source_id="gis-1", name="Lot", lat=32.08, lon=34.78))
    await db_session.commit()
    lot = (await db_session.execute(select(PublicLot))).scalar_one()
    assert lot.city == "tel_aviv"
    assert lot.status == LotStatus.UNKNOWN


async def test_booking_idempotency_key_unique_and_tz_aware(db_session: AsyncSession) -> None:
    host = User(email="h@example.com", google_sub="h")
    driver = User(email="d@example.com", google_sub="d")
    db_session.add_all([host, driver])
    await db_session.flush()
    listing = Listing(host_id=host.id, lat=32.0, lon=34.8, access_type="open")
    db_session.add(listing)
    await db_session.flush()
    assert listing.city == "tel_aviv"
    assert listing.state == ListingState.DRAFT

    start = datetime.now(UTC)
    end = start + timedelta(hours=2)
    db_session.add(
        Booking(
            listing_id=listing.id,
            driver_id=driver.id,
            start_at=start,
            end_at=end,
            idempotency_key="k1",
        )
    )
    await db_session.commit()
    b = (await db_session.execute(select(Booking))).scalar_one()
    assert b.status == BookingStatus.QUOTED
    assert b.start_at.tzinfo is not None
    assert isinstance(b.id, uuid.UUID)

    db_session.add(
        Booking(
            listing_id=listing.id,
            driver_id=driver.id,
            start_at=start,
            end_at=end,
            idempotency_key="k1",
        )
    )
    with pytest.raises(IntegrityError):
        await db_session.commit()
