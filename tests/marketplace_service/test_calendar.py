from datetime import date, timedelta
from decimal import Decimal

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from services.marketplace_service.services.slots import Slot, slot_bounds
from services.shared.models import (
    AvailabilityWindow,
    Booking,
    BookingStatus,
    Listing,
    ListingState,
    PackageType,
    User,
)

D = date(2030, 1, 5)


async def calendar_listing(
    db_session: AsyncSession, host: User, state: ListingState = ListingState.ACTIVE
) -> Listing:
    listing = Listing(
        host_id=host.id,
        lat=32.08,
        lon=34.78,
        access_type="gate_code",
        parking_right_type="owned",
        rental_eligibility="permitted",
        state=state,
    )
    db_session.add(listing)
    await db_session.flush()
    for offset in range(3):
        s, e = slot_bounds(D + timedelta(days=offset), Slot.DAY)
        db_session.add(
            AvailabilityWindow(
                listing_id=listing.id,
                start_at=s,
                end_at=e,
                package_type=PackageType.DAILY,
                price=Decimal("40"),
            )
        )
    s, e = slot_bounds(D, Slot.NIGHT)
    db_session.add(
        AvailabilityWindow(
            listing_id=listing.id,
            start_at=s,
            end_at=e,
            package_type=PackageType.NIGHTLY,
            price=Decimal("25"),
        )
    )
    await db_session.commit()
    return listing


async def get_calendar(
    client: httpx.AsyncClient, listing: Listing, start: date, end: date
) -> httpx.Response:
    return await client.get(
        f"/v1/listings/{listing.id}/calendar",
        params={"from": start.isoformat(), "to": end.isoformat()},
    )


async def test_calendar_marks_free_booked_closed(
    authed_client: httpx.AsyncClient, db_session: AsyncSession, host_a: User, driver_b: User
) -> None:
    listing = await calendar_listing(db_session, host_a)
    s, e = slot_bounds(D, Slot.DAY)
    db_session.add(
        Booking(
            listing_id=listing.id,
            driver_id=driver_b.id,
            start_at=s,
            end_at=e,
            status=BookingStatus.CONFIRMED,
            idempotency_key="cal-test-1",
        )
    )
    await db_session.commit()

    resp = await get_calendar(authed_client, listing, D, D + timedelta(days=3))
    assert resp.status_code == 200, resp.text
    days = {d["date"]: d for d in resp.json()["days"]}
    assert len(days) == 4
    d0, d1, d3 = (
        days[D.isoformat()],
        days[(D + timedelta(1)).isoformat()],
        days[(D + timedelta(3)).isoformat()],
    )
    assert (d0["day"], d0["night"]) == ("booked", "free")
    assert (d1["day"], d1["night"]) == ("free", "closed")
    assert (d3["day"], d3["night"]) == ("closed", "closed")
    assert Decimal(d1["day_price"]) == Decimal("40")
    assert Decimal(d0["night_price"]) == Decimal("25")
    assert d0["day_price"] is None


async def test_calendar_hides_booking_details(
    authed_client: httpx.AsyncClient, db_session: AsyncSession, host_a: User, driver_b: User
) -> None:
    listing = await calendar_listing(db_session, host_a)
    s, e = slot_bounds(D, Slot.DAY)
    booking = Booking(
        listing_id=listing.id,
        driver_id=driver_b.id,
        start_at=s,
        end_at=e,
        status=BookingStatus.CONFIRMED,
        idempotency_key="cal-test-2",
    )
    db_session.add(booking)
    await db_session.commit()
    resp = await get_calendar(authed_client, listing, D, D)
    text = resp.text
    assert str(booking.id) not in text
    assert str(driver_b.id) not in text
    assert "total" not in text


async def test_calendar_rejects_bad_ranges(
    authed_client: httpx.AsyncClient, db_session: AsyncSession, host_a: User
) -> None:
    listing = await calendar_listing(db_session, host_a)
    assert (await get_calendar(authed_client, listing, D, D - timedelta(days=1))).status_code == 422
    assert (
        await get_calendar(authed_client, listing, D, D + timedelta(days=400))
    ).status_code == 422


async def test_calendar_paused_listing_all_closed(
    authed_client: httpx.AsyncClient, db_session: AsyncSession, host_a: User
) -> None:
    listing = await calendar_listing(db_session, host_a, ListingState.PAUSED)
    resp = await get_calendar(authed_client, listing, D, D + timedelta(days=2))
    assert resp.status_code == 200
    assert all(d["day"] == "closed" and d["night"] == "closed" for d in resp.json()["days"])
