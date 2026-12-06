import asyncio
from collections.abc import AsyncGenerator, Awaitable, Callable
from decimal import Decimal

import httpx
import pytest
from sqlalchemy import delete, false, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from services.marketplace_service.main import app
from services.marketplace_service.services import bookings as booking_svc
from services.shared.database import get_session
from services.shared.models import (
    AvailabilityWindow,
    Booking,
    BookingStatus,
    Listing,
    ListingState,
    PackageType,
    Payment,
    User,
)
from tests.conftest import TEST_DATABASE_URL
from tests.marketplace_service.conftest import at, book, quote


async def make_quote(client: httpx.AsyncClient, listing: Listing, s: int, e: int) -> str:
    resp = await quote(client, listing.id, at(s), at(e))
    assert resp.status_code == 201, resp.text
    return str(resp.json()["id"])


async def request_booking(client: httpx.AsyncClient, quote_id: str, key: str) -> httpx.Response:
    return await client.post(
        "/v1/bookings/requests", json={"quote_id": quote_id, "idempotency_key": key}
    )


async def test_booking_request_is_pending_and_host_approval_charges_once(
    authed_client: httpx.AsyncClient,
    authed_host_client: httpx.AsyncClient,
    listing: Listing,
    db_session: AsyncSession,
) -> None:
    qid = await make_quote(authed_client, listing, 10, 12)
    pending = await request_booking(authed_client, qid, "request-1")
    assert pending.status_code == 201
    assert pending.json()["status"] == "pending"
    assert pending.json()["payment_status"] == "pending"
    booking_id = pending.json()["id"]
    assert (await authed_host_client.post(f"/v1/bookings/{booking_id}/approve")).status_code == 200
    rows = (await db_session.execute(select(Payment))).scalars().all()
    assert len(rows) == 1
    assert rows[0].status.value == "paid"
    assert (await authed_host_client.post(f"/v1/bookings/{booking_id}/approve")).status_code == 409


async def test_booking_request_owner_isolation_and_decline(
    authed_client: httpx.AsyncClient,
    authed_host_client: httpx.AsyncClient,
    authed_host_b_client: httpx.AsyncClient,
    listing: Listing,
) -> None:
    qid = await make_quote(authed_client, listing, 13, 14)
    pending = await request_booking(authed_client, qid, "request-2")
    booking_id = pending.json()["id"]
    assert (
        await authed_host_b_client.post(f"/v1/bookings/{booking_id}/decline")
    ).status_code == 404
    declined = await authed_host_client.post(f"/v1/bookings/{booking_id}/decline")
    assert declined.status_code == 200
    assert declined.json()["status"] == "declined"
    assert declined.json()["payment_status"] == "pending"


async def test_pending_request_can_be_cancelled_without_charge(
    authed_client: httpx.AsyncClient, listing: Listing
) -> None:
    qid = await make_quote(authed_client, listing, 15, 16)
    pending = await request_booking(authed_client, qid, "request-3")
    cancelled = await authed_client.post(f"/v1/bookings/{pending.json()['id']}/cancel")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    assert cancelled.json()["payment_status"] == "failed"


async def test_booking_confirms_with_valid_quote(
    authed_client: httpx.AsyncClient, listing: Listing, db_session: AsyncSession
) -> None:
    qid = await make_quote(authed_client, listing, 10, 12)
    resp = await book(authed_client, qid, "key1")
    assert resp.status_code == 201
    body = resp.json()
    assert body["status"] == "confirmed"
    assert body["payment_status"] == "paid"
    assert body["total"] == "30.00"
    assert body["listing_id"] == str(listing.id)
    assert (body["nav_lat"], body["nav_lon"]) == (listing.lat, listing.lon)
    payment = (await db_session.execute(select(Payment))).scalar_one()
    assert payment.provider == "mock"
    assert str(payment.amount) == "30.00"


async def test_idempotent_retry_returns_same_booking(
    authed_client: httpx.AsyncClient, listing: Listing, db_session: AsyncSession
) -> None:
    qid = await make_quote(authed_client, listing, 10, 12)
    resp1 = await book(authed_client, qid, "key1")
    resp2 = await book(authed_client, qid, "key1")
    assert (resp1.status_code, resp2.status_code) == (201, 200)  # replay returns 200
    assert resp1.json() == resp2.json()
    assert len((await db_session.execute(select(Booking))).scalars().all()) == 1
    assert len((await db_session.execute(select(Payment))).scalars().all()) == 1


async def test_idempotency_key_reused_with_other_quote_conflicts(
    authed_client: httpx.AsyncClient, listing: Listing
) -> None:
    q1 = await make_quote(authed_client, listing, 10, 12)
    q2 = await make_quote(authed_client, listing, 14, 16)
    assert (await book(authed_client, q1, "key1")).status_code == 201
    resp = await book(authed_client, q2, "key1")
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "CONFLICT"


async def test_idempotency_key_reused_by_other_driver_conflicts(
    authed_client: httpx.AsyncClient, authed_client_b: httpx.AsyncClient, listing: Listing
) -> None:
    q1 = await make_quote(authed_client, listing, 10, 12)
    q2 = await make_quote(authed_client_b, listing, 14, 16)
    assert (await book(authed_client, q1, "key1")).status_code == 201
    resp = await book(authed_client_b, q2, "key1")
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "CONFLICT"


async def test_booking_someone_elses_quote_forbidden(
    authed_client: httpx.AsyncClient, authed_client_b: httpx.AsyncClient, listing: Listing
) -> None:
    qid = await make_quote(authed_client, listing, 10, 12)
    resp = await book(authed_client_b, qid, "key1")
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "FORBIDDEN"


async def test_unknown_quote_404(authed_client: httpx.AsyncClient) -> None:
    resp = await book(authed_client, "00000000-0000-0000-0000-000000000000", "k")
    assert resp.status_code == 404


async def test_overlapping_booking_rejected(
    authed_client: httpx.AsyncClient, authed_client_b: httpx.AsyncClient, listing: Listing
) -> None:
    # Both drivers quote the same slot before either books; the second booking must lose.
    q1 = await make_quote(authed_client, listing, 10, 12)
    q2 = await make_quote(authed_client_b, listing, 11, 13)
    assert (await book(authed_client, q1, "key1")).status_code == 201
    resp = await book(authed_client_b, q2, "key2")
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "CONFLICT"


async def test_adjacent_bookings_both_succeed(
    authed_client: httpx.AsyncClient, authed_client_b: httpx.AsyncClient, listing: Listing
) -> None:
    q1 = await make_quote(authed_client, listing, 10, 12)
    q2 = await make_quote(authed_client_b, listing, 12, 14)
    assert (await book(authed_client, q1, "key1")).status_code == 201
    assert (await book(authed_client_b, q2, "key2")).status_code == 201


async def test_concurrent_overlapping_bookings_exactly_one_wins(
    authed_client: httpx.AsyncClient,
    authed_client_b: httpx.AsyncClient,
    listing: Listing,
    db_session: AsyncSession,
) -> None:
    q1 = await make_quote(authed_client, listing, 10, 12)
    q2 = await make_quote(authed_client_b, listing, 11, 13)

    # Requests now get independent sessions/connections instead of the shared test session.
    engine = create_async_engine(TEST_DATABASE_URL)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def per_request_session() -> AsyncGenerator[AsyncSession]:
        async with factory() as session:
            yield session

    app.dependency_overrides[get_session] = per_request_session
    try:
        r1, r2 = await asyncio.gather(
            book(authed_client, q1, "key-a"), book(authed_client_b, q2, "key-b")
        )
    finally:
        await engine.dispose()
    assert sorted([r1.status_code, r2.status_code]) == [201, 409]
    loser = r1 if r1.status_code == 409 else r2
    assert loser.json()["error"]["code"] == "CONFLICT"
    db_session.expire_all()
    confirmed = (
        (await db_session.execute(select(Booking).where(Booking.status == BookingStatus.CONFIRMED)))
        .scalars()
        .all()
    )
    assert len(confirmed) == 1


async def test_db_constraint_rejects_overlap_even_without_service_checks(
    db_session: AsyncSession, listing: Listing, driver_a: User
) -> None:
    import pytest
    from sqlalchemy.exc import IntegrityError

    for i, (s, e) in enumerate([(10, 12), (11, 13)]):
        db_session.add(
            Booking(
                listing_id=listing.id,
                driver_id=driver_a.id,
                start_at=at(s),
                end_at=at(e),
                status=BookingStatus.CONFIRMED,
                idempotency_key=f"raw-{i}",
            )
        )
        if i == 0:
            await db_session.commit()
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()


async def test_cancel_by_driver_releases_slot(
    authed_client: httpx.AsyncClient, authed_client_b: httpx.AsyncClient, listing: Listing
) -> None:
    qid = await make_quote(authed_client, listing, 10, 12)
    booking = (await book(authed_client, qid, "key1")).json()
    resp = await authed_client.post(f"/v1/bookings/{booking['id']}/cancel")
    assert resp.status_code == 200
    assert resp.json()["status"] == "cancelled"
    assert resp.json()["payment_status"] == "refunded"
    # The same slot can be booked again.
    q2 = await make_quote(authed_client_b, listing, 10, 12)
    assert (await book(authed_client_b, q2, "key2")).status_code == 201


async def test_cancel_by_other_user_forbidden(
    authed_client: httpx.AsyncClient, authed_client_b: httpx.AsyncClient, listing: Listing
) -> None:
    qid = await make_quote(authed_client, listing, 10, 12)
    booking = (await book(authed_client, qid, "key1")).json()
    resp = await authed_client_b.post(f"/v1/bookings/{booking['id']}/cancel")
    assert resp.status_code == 403


async def test_cancel_twice_conflicts(authed_client: httpx.AsyncClient, listing: Listing) -> None:
    qid = await make_quote(authed_client, listing, 10, 12)
    booking = (await book(authed_client, qid, "key1")).json()
    assert (await authed_client.post(f"/v1/bookings/{booking['id']}/cancel")).status_code == 200
    resp = await authed_client.post(f"/v1/bookings/{booking['id']}/cancel")
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "CONFLICT"


async def test_cancel_missing_booking_404(authed_client: httpx.AsyncClient) -> None:
    resp = await authed_client.post("/v1/bookings/00000000-0000-0000-0000-000000000000/cancel")
    assert resp.status_code == 404


async def test_book_paused_listing_not_available(
    authed_client: httpx.AsyncClient,
    make_listing: Callable[..., Awaitable[Listing]],
    db_session: AsyncSession,
) -> None:
    lst = await make_listing()
    qid = await make_quote(authed_client, lst, 10, 12)
    lst.state = ListingState.PAUSED
    await db_session.commit()
    resp = await book(authed_client, qid, "k")
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "NOT_AVAILABLE"


async def test_integrity_backstop_maps_overlap_constraint_to_already_booked(
    authed_client: httpx.AsyncClient,
    authed_client_b: httpx.AsyncClient,
    listing: Listing,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    q1 = await make_quote(authed_client, listing, 10, 12)
    q2 = await make_quote(authed_client_b, listing, 11, 13)
    assert (await book(authed_client, q1, "key1")).status_code == 201
    # Skip the service-level clash check so the DB exclusion constraint is the one that fires.
    monkeypatch.setattr(
        booking_svc,
        "overlapping_bookings_stmt",
        lambda *_a, **_k: select(Booking).where(false()),
    )
    resp = await book(authed_client_b, q2, "key2")
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "CONFLICT"
    assert "already booked" in resp.json()["error"]["message"]


async def test_integrity_backstop_maps_idempotency_constraint(
    authed_client: httpx.AsyncClient,
    authed_client_b: httpx.AsyncClient,
    listing: Listing,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    q1 = await make_quote(authed_client, listing, 10, 12)
    q2 = await make_quote(authed_client_b, listing, 14, 16)
    assert (await book(authed_client, q1, "same-key")).status_code == 201

    async def no_replay(*_a: object, **_k: object) -> None:
        return None

    monkeypatch.setattr(booking_svc, "_replay", no_replay)  # simulate the race window
    resp = await book(authed_client_b, q2, "same-key")
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "CONFLICT"
    assert "idempotency" in resp.json()["error"]["message"].lower()


def test_unknown_integrity_error_is_reraised() -> None:
    class Orig(Exception):
        constraint_name = "payments_booking_id_fkey"

    exc = IntegrityError("stmt", {}, Orig())
    with pytest.raises(IntegrityError):
        booking_svc.raise_for_integrity_error(exc)


async def test_my_bookings_lists_only_own_newest_first(
    authed_client: httpx.AsyncClient,
    authed_client_b: httpx.AsyncClient,
    listing: Listing,
) -> None:
    q1 = await make_quote(authed_client, listing, 8, 9)
    q2 = await make_quote(authed_client, listing, 14, 16)
    q3 = await make_quote(authed_client_b, listing, 11, 12)
    b1 = (await book(authed_client, q1, "m1")).json()
    b2 = (await book(authed_client, q2, "m2")).json()
    await book(authed_client_b, q3, "m3")
    await authed_client.post(f"/v1/bookings/{b1['id']}/cancel")

    resp = await authed_client.get("/v1/bookings/mine")
    assert resp.status_code == 200
    rows = resp.json()
    assert [r["id"] for r in rows] == [b2["id"], b1["id"]]
    assert [r["status"] for r in rows] == ["confirmed", "cancelled"]
    assert (rows[0]["nav_lat"], rows[0]["nav_lon"]) == (listing.lat, listing.lon)
    assert rows[0]["listing_id"] == str(listing.id)
    assert (await authed_client_b.get("/v1/bookings/mine")).json()[0]["status"] == "confirmed"


async def test_my_bookings_requires_auth() -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        assert (await client.get("/v1/bookings/mine")).status_code == 401


async def test_listing_bookings_host_only(
    authed_client: httpx.AsyncClient,
    authed_host_client: httpx.AsyncClient,
    authed_host_b_client: httpx.AsyncClient,
    listing: Listing,
) -> None:
    qid = await make_quote(authed_client, listing, 10, 12)
    b = (await book(authed_client, qid, "h1")).json()
    resp = await authed_host_client.get(f"/v1/listings/{listing.id}/bookings")
    assert resp.status_code == 200
    assert [r["id"] for r in resp.json()] == [b["id"]]
    other = await authed_host_b_client.get(f"/v1/listings/{listing.id}/bookings")
    assert other.status_code == 403
    driver = await authed_client.get(f"/v1/listings/{listing.id}/bookings")
    assert driver.status_code == 403
    missing = await authed_host_client.get(
        "/v1/listings/00000000-0000-0000-0000-000000000000/bookings"
    )
    assert missing.status_code == 404


async def test_booking_rejected_when_windows_replaced_after_quote(
    authed_client: httpx.AsyncClient,
    listing: Listing,
    db_session: AsyncSession,
) -> None:
    qid = await make_quote(authed_client, listing, 10, 12)
    await db_session.execute(
        delete(AvailabilityWindow).where(AvailabilityWindow.listing_id == listing.id)
    )
    db_session.add(
        AvailabilityWindow(
            listing_id=listing.id,
            start_at=at(14),
            end_at=at(18),
            package_type=PackageType.HOURLY,
            price=Decimal("15.00"),
        )
    )
    await db_session.commit()
    resp = await book(authed_client, qid, "w1")
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "NOT_AVAILABLE"
