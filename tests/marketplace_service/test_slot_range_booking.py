from datetime import date, timedelta
from decimal import Decimal

import httpx
import pytest
from sqlalchemy import func, inspect, select
from sqlalchemy.ext.asyncio import AsyncSession

from services.marketplace_service.services.quotes import JERUSALEM
from services.marketplace_service.services.slots import Slot, slot_bounds
from services.shared.auth import create_jwt
from services.shared.config import settings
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


async def slot_listing(db_session: AsyncSession, host: User, days: int = 20) -> Listing:
    listing = Listing(
        host_id=host.id,
        lat=32.08,
        lon=34.78,
        access_type="gate_code",
        parking_right_type="owned",
        rental_eligibility="permitted",
        state=ListingState.ACTIVE,
    )
    db_session.add(listing)
    await db_session.flush()
    for offset in range(days):
        for slot, package, price in (
            (Slot.DAY, PackageType.DAILY, "40"),
            (Slot.NIGHT, PackageType.NIGHTLY, "25"),
        ):
            s, e = slot_bounds(D + timedelta(days=offset), slot)
            db_session.add(
                AvailabilityWindow(
                    listing_id=listing.id,
                    start_at=s,
                    end_at=e,
                    package_type=package,
                    price=Decimal(price),
                )
            )
    await db_session.commit()
    return listing


async def add_booking(
    db_session: AsyncSession, listing: Listing, driver: User, day: date, key: str
) -> None:
    s, e = slot_bounds(day, Slot.DAY)
    db_session.add(
        Booking(
            listing_id=listing.id,
            driver_id=driver.id,
            start_at=s,
            end_at=e,
            status=BookingStatus.CONFIRMED,
            idempotency_key=key,
        )
    )
    await db_session.commit()


async def book_range(
    client: httpx.AsyncClient,
    listing: Listing,
    start: date,
    end: date,
    key: str,
    slot: str = "day",
) -> httpx.Response:
    return await client.post(
        "/v1/bookings/slot-range",
        json={
            "listing_id": str(listing.id),
            "slot": slot,
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "idempotency_key": key,
        },
    )


async def booking_count(db_session: AsyncSession, driver: User) -> int:
    # The app shares this session and may have rolled it back, expiring ``driver``;
    # its identity key survives expiry without a lazy load.
    driver_id = inspect(driver).identity[0]
    return int(
        await db_session.scalar(
            select(func.count()).select_from(Booking).where(Booking.driver_id == driver_id)
        )
        or 0
    )


async def test_week_of_days_creates_seven_grouped_bookings(
    authed_client: httpx.AsyncClient, db_session: AsyncSession, host_a: User
) -> None:
    listing = await slot_listing(db_session, host_a)
    resp = await book_range(authed_client, listing, D, D + timedelta(days=6), "week")
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["nights_or_days"] == 7
    assert len(body["bookings"]) == 7
    assert {b["booking_group_id"] for b in body["bookings"]} == {body["booking_group_id"]}
    assert sum(Decimal(b["total"]) for b in body["bookings"]) == Decimal(body["total"])
    assert Decimal(body["total"]) == Decimal("280.00")
    for b in body["bookings"]:
        start = Booking.start_at.type.python_type.fromisoformat(b["start_at"])
        assert start.astimezone(JERUSALEM).hour == 7


async def test_week_of_nights_uses_night_price(
    authed_client: httpx.AsyncClient, db_session: AsyncSession, host_a: User
) -> None:
    listing = await slot_listing(db_session, host_a)
    resp = await book_range(authed_client, listing, D, D + timedelta(days=2), "n3", "night")
    assert resp.status_code == 201, resp.text
    assert Decimal(resp.json()["total"]) == Decimal("75.00")


async def test_range_with_one_booked_date_books_nothing(
    authed_client: httpx.AsyncClient,
    db_session: AsyncSession,
    host_a: User,
    driver_a: User,
    driver_b: User,
) -> None:
    listing = await slot_listing(db_session, host_a)
    taken = D + timedelta(days=3)
    await add_booking(db_session, listing, driver_b, taken, "other-driver")
    resp = await book_range(authed_client, listing, D, D + timedelta(days=6), "blocked")
    assert resp.status_code == 409, resp.text
    assert taken.isoformat() in resp.text
    assert await booking_count(db_session, driver_a) == 0


async def test_closed_date_in_range_is_422(
    authed_client: httpx.AsyncClient, db_session: AsyncSession, host_a: User, driver_a: User
) -> None:
    listing = await slot_listing(db_session, host_a, days=3)
    resp = await book_range(authed_client, listing, D, D + timedelta(days=5), "closed")
    assert resp.status_code == 422, resp.text
    assert (D + timedelta(days=3)).isoformat() in resp.text
    assert await booking_count(db_session, driver_a) == 0


async def test_driver_overlap_elsewhere_is_409(
    authed_client: httpx.AsyncClient, db_session: AsyncSession, host_a: User, driver_a: User
) -> None:
    listing = await slot_listing(db_session, host_a)
    other = await slot_listing(db_session, host_a)
    await add_booking(db_session, other, driver_a, D + timedelta(days=1), "mine-elsewhere")
    resp = await book_range(authed_client, listing, D, D + timedelta(days=2), "overlap")
    assert resp.status_code == 409, resp.text
    assert await booking_count(db_session, driver_a) == 1


async def test_second_overlapping_range_by_other_driver_fails_cleanly(
    authed_client: httpx.AsyncClient,
    authed_client_b: httpx.AsyncClient,
    db_session: AsyncSession,
    host_a: User,
    driver_b: User,
) -> None:
    listing = await slot_listing(db_session, host_a)
    first = await book_range(authed_client, listing, D, D + timedelta(days=6), "a-range")
    assert first.status_code == 201, first.text
    second = await book_range(
        authed_client_b, listing, D + timedelta(days=5), D + timedelta(days=8), "b-range"
    )
    assert second.status_code == 409, second.text
    assert await booking_count(db_session, driver_b) == 0


async def test_idempotent_retry_returns_200_same_group(
    authed_client: httpx.AsyncClient, db_session: AsyncSession, host_a: User, driver_a: User
) -> None:
    listing = await slot_listing(db_session, host_a)
    first = await book_range(authed_client, listing, D, D + timedelta(days=2), "retry")
    again = await book_range(authed_client, listing, D, D + timedelta(days=2), "retry")
    assert first.status_code == 201 and again.status_code == 200, again.text
    assert again.json()["booking_group_id"] == first.json()["booking_group_id"]
    assert await booking_count(db_session, driver_a) == 3


async def test_non_dev_env_is_403(
    authed_client: httpx.AsyncClient,
    db_session: AsyncSession,
    host_a: User,
    driver_a: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    listing = await slot_listing(db_session, host_a)
    monkeypatch.setattr(settings, "ENV", "prod")
    monkeypatch.setattr(settings, "JWT_SECRET", "a-long-nondefault-test-secret-32-bytes")
    authed_client.headers["Authorization"] = f"Bearer {create_jwt(driver_a.id, ['driver'])}"
    resp = await book_range(authed_client, listing, D, D, "prod")
    assert resp.status_code == 403, resp.text


async def test_range_over_365_days_is_422(
    authed_client: httpx.AsyncClient, db_session: AsyncSession, host_a: User
) -> None:
    listing = await slot_listing(db_session, host_a, days=1)
    resp = await book_range(authed_client, listing, D, D + timedelta(days=365), "long")
    assert resp.status_code == 422, resp.text


async def test_range_starting_in_the_past_is_422(
    authed_client: httpx.AsyncClient, db_session: AsyncSession, host_a: User
) -> None:
    listing = await slot_listing(db_session, host_a)
    resp = await book_range(authed_client, listing, date(2029, 12, 1), D, "past")
    assert resp.status_code == 422, resp.text
