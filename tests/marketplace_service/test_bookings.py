import asyncio
import uuid
from collections.abc import AsyncGenerator, Awaitable, Callable
from datetime import datetime
from decimal import Decimal
from uuid import UUID

import httpx
import pytest
from sqlalchemy import delete, false, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from services.marketplace_service.main import app
from services.marketplace_service.services import bookings as booking_svc
from services.shared.auth import create_jwt
from services.shared.config import settings
from services.shared.database import get_session
from services.shared.errors import AppError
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
from tests.conftest import TEST_DATABASE_URL, _test_database_connect_args
from tests.marketplace_service.conftest import at, book, quote


async def make_quote(client: httpx.AsyncClient, listing: Listing, s: int, e: int) -> str:
    resp = await quote(client, listing.id, at(s), at(e))
    assert resp.status_code == 201, resp.text
    return str(resp.json()["id"])


async def request_booking(client: httpx.AsyncClient, quote_id: str, key: str) -> httpx.Response:
    return await client.post(
        "/v1/bookings/requests", json={"quote_id": quote_id, "idempotency_key": key}
    )


async def test_direct_booking_service_is_disabled_in_production(monkeypatch) -> None:
    monkeypatch.setattr(settings, "ENV", "prod")
    async with AsyncSession() as session:
        with pytest.raises(AppError) as error:
            await booking_svc.create_booking(session, uuid.uuid4(), uuid.uuid4(), "new-booking")
    assert error.value.status == 403


async def test_direct_booking_is_blocked_in_production(
    authed_client: httpx.AsyncClient,
    driver_a: User,
    listing: Listing,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    qid = await make_quote(authed_client, listing, 10, 12)
    monkeypatch.setattr(settings, "ENV", "prod")
    monkeypatch.setattr(settings, "JWT_SECRET", "a-long-nondefault-test-secret-32-bytes")
    authed_client.headers["Authorization"] = f"Bearer {create_jwt(driver_a.id, ['driver'])}"

    response = await book(authed_client, qid, "production-direct")
    assert response.status_code == 403, response.text
    assert (await db_session.execute(select(Booking))).first() is None
    assert (await db_session.execute(select(Payment))).first() is None


async def test_host_approval_cannot_simulate_payment_in_production(
    authed_client: httpx.AsyncClient,
    authed_host_client: httpx.AsyncClient,
    host_a: User,
    listing: Listing,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    qid = await make_quote(authed_client, listing, 10, 12)
    pending = await request_booking(authed_client, qid, "production-approval")
    assert pending.status_code == 201, pending.text
    booking_id = pending.json()["id"]
    monkeypatch.setattr(settings, "ENV", "prod")
    monkeypatch.setattr(settings, "JWT_SECRET", "a-long-nondefault-test-secret-32-bytes")
    authed_host_client.headers["Authorization"] = f"Bearer {create_jwt(host_a.id, ['host'])}"

    response = await authed_host_client.post(f"/v1/bookings/{booking_id}/approve")
    assert response.status_code == 403, response.text
    booking = (await db_session.execute(select(Booking))).scalar_one()
    payment = (await db_session.execute(select(Payment))).scalar_one()
    assert booking.status.value == "pending"
    assert payment.status.value == "pending"


async def test_disabled_request_booking_creates_no_booking_or_payment(
    authed_client: httpx.AsyncClient,
    listing: Listing,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    qid = await make_quote(authed_client, listing, 10, 12)
    monkeypatch.setattr(settings, "MARKETPLACE_REQUEST_BOOKING_ENABLED", False)

    response = await request_booking(authed_client, qid, "disabled-request")

    assert response.status_code == 403, response.text
    assert (await db_session.execute(select(Booking))).first() is None
    assert (await db_session.execute(select(Payment))).first() is None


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
    assert declined.json()["payment_status"] == "failed"


async def test_pending_request_can_be_cancelled_without_charge(
    authed_client: httpx.AsyncClient, listing: Listing
) -> None:
    qid = await make_quote(authed_client, listing, 15, 16)
    pending = await request_booking(authed_client, qid, "request-3")
    cancelled = await authed_client.post(f"/v1/bookings/{pending.json()['id']}/cancel")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    assert cancelled.json()["payment_status"] == "failed"


async def test_instant_replay_finds_booking_stored_with_legacy_unprefixed_key(
    authed_client: httpx.AsyncClient, listing: Listing, db_session: AsyncSession
) -> None:
    qid = await make_quote(authed_client, listing, 10, 12)
    first = await book(authed_client, qid, "legacy-key")
    stored = (await db_session.execute(select(Booking))).scalar_one()
    stored.idempotency_key = "legacy-key"  # as written before keys were namespaced
    await db_session.commit()

    retry = await book(authed_client, qid, "legacy-key")

    assert retry.status_code == 200, retry.text
    assert retry.json()["id"] == first.json()["id"]


@pytest.mark.parametrize("legacy_key", [False, True])
async def test_instant_booking_replays_after_cancellation(
    authed_client: httpx.AsyncClient,
    listing: Listing,
    db_session: AsyncSession,
    legacy_key: bool,
) -> None:
    qid = await make_quote(authed_client, listing, 10, 12)
    first = await book(authed_client, qid, "retry-cancelled")
    assert first.status_code == 201, first.text
    if legacy_key:
        stored = (await db_session.execute(select(Booking))).scalar_one()
        stored.idempotency_key = "retry-cancelled"
        await db_session.commit()
    booking_id = first.json()["id"]
    assert (await authed_client.post(f"/v1/bookings/{booking_id}/cancel")).status_code == 200

    retry = await book(authed_client, qid, "retry-cancelled")

    assert retry.status_code == 200, retry.text
    assert retry.json()["id"] == booking_id
    assert retry.json()["status"] == "cancelled"
    assert retry.json()["payment_status"] == "refunded"
    assert len((await db_session.execute(select(Payment))).scalars().all()) == 1


@pytest.mark.parametrize(
    ("action", "status", "payment"),
    [
        ("approve", "confirmed", "paid"),
        ("decline", "declined", "failed"),
        ("cancel", "cancelled", "failed"),
    ],
)
async def test_booking_request_replays_after_host_or_driver_action(
    authed_client: httpx.AsyncClient,
    authed_host_client: httpx.AsyncClient,
    listing: Listing,
    db_session: AsyncSession,
    action: str,
    status: str,
    payment: str,
) -> None:
    qid = await make_quote(authed_client, listing, 10, 12)
    created = await request_booking(authed_client, qid, "request-replay")
    assert created.status_code == 201, created.text
    booking_id = created.json()["id"]
    actor = authed_client if action == "cancel" else authed_host_client
    assert (await actor.post(f"/v1/bookings/{booking_id}/{action}")).status_code == 200

    replay = await request_booking(authed_client, qid, "request-replay")

    assert replay.status_code == 200, replay.text
    assert replay.json()["id"] == booking_id
    assert replay.json()["status"] == status
    assert replay.json()["payment_status"] == payment
    assert len((await db_session.execute(select(Payment))).scalars().all()) == 1


@pytest.mark.parametrize("request_first", [False, True])
async def test_booking_key_cannot_be_reused_for_another_mode(
    authed_client: httpx.AsyncClient, listing: Listing, request_first: bool
) -> None:
    qid = await make_quote(authed_client, listing, 10, 12)
    first, second = (request_booking, book) if request_first else (book, request_booking)
    assert (await first(authed_client, qid, "cross-mode")).status_code == 201

    conflict = await second(authed_client, qid, "cross-mode")

    assert conflict.status_code == 409, conflict.text
    assert "booking mode" in conflict.json()["error"]["message"]


async def test_instant_key_cannot_replay_a_namespaced_request(
    authed_client: httpx.AsyncClient, listing: Listing
) -> None:
    qid = await make_quote(authed_client, listing, 10, 12)
    pending = await request_booking(authed_client, qid, "shared")

    instant = await book(authed_client, qid, "request:shared")

    assert instant.status_code == 201, instant.text
    assert instant.json()["id"] != pending.json()["id"]


async def _concurrent_posts(
    calls: list[tuple[User, str]],
    auth_headers: Callable[[User], dict[str, str]],
    payload: dict[str, str] | None = None,
) -> list[httpx.Response]:
    """Run POSTs at the same time, each request on its own database session."""
    engine = create_async_engine(
        TEST_DATABASE_URL, pool_size=len(calls), connect_args=_test_database_connect_args()
    )
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def per_request_session() -> AsyncGenerator[AsyncSession]:
        async with factory() as session:
            yield session

    original_session = app.dependency_overrides.get(get_session)
    app.dependency_overrides[get_session] = per_request_session
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            return await asyncio.gather(
                *(
                    client.post(path, headers=auth_headers(user), json=payload)
                    for user, path in calls
                )
            )
    finally:
        if original_session is None:
            app.dependency_overrides.pop(get_session, None)
        else:
            app.dependency_overrides[get_session] = original_session
        await engine.dispose()


async def test_concurrent_approvals_of_overlapping_requests_exactly_one_wins(
    authed_client: httpx.AsyncClient,
    authed_client_b: httpx.AsyncClient,
    listing: Listing,
    host_a: User,
    auth_headers: Callable[[User], dict[str, str]],
    db_session: AsyncSession,
) -> None:
    first = await request_booking(
        authed_client, await make_quote(authed_client, listing, 10, 12), "race-a"
    )
    second = await request_booking(
        authed_client_b, await make_quote(authed_client_b, listing, 11, 13), "race-b"
    )

    responses = await _concurrent_posts(
        [(host_a, f"/v1/bookings/{r.json()['id']}/approve") for r in (first, second)],
        auth_headers,
    )

    assert sorted(r.status_code for r in responses) == [200, 409]
    db_session.expire_all()
    payments = (await db_session.execute(select(Payment))).scalars().all()
    assert sorted(p.status.value for p in payments) == ["paid", "pending"]


async def test_concurrent_approvals_prevent_driver_overlap_across_listings(
    authed_client: httpx.AsyncClient,
    listing: Listing,
    make_listing: Callable[..., Awaitable[Listing]],
    host_a: User,
    host_b: User,
    auth_headers: Callable[[User], dict[str, str]],
    db_session: AsyncSession,
) -> None:
    other_listing = await make_listing(host=host_b)
    first = await request_booking(
        authed_client, await make_quote(authed_client, listing, 10, 12), "driver-race-a"
    )
    second = await request_booking(
        authed_client,
        await make_quote(authed_client, other_listing, 10, 12),
        "driver-race-b",
    )

    responses = await _concurrent_posts(
        [
            (host_a, f"/v1/bookings/{first.json()['id']}/approve"),
            (host_b, f"/v1/bookings/{second.json()['id']}/approve"),
        ],
        auth_headers,
    )

    assert sorted(response.status_code for response in responses) == [200, 409]
    db_session.expire_all()
    confirmed = (
        (await db_session.execute(select(Booking).where(Booking.status == BookingStatus.CONFIRMED)))
        .scalars()
        .all()
    )
    payments = (await db_session.execute(select(Payment))).scalars().all()
    assert len(confirmed) == 1
    assert sorted(payment.status.value for payment in payments) == ["paid", "pending"]


async def test_concurrent_approve_and_cancel_leave_consistent_payment(
    authed_client: httpx.AsyncClient,
    listing: Listing,
    host_a: User,
    driver_a: User,
    auth_headers: Callable[[User], dict[str, str]],
    db_session: AsyncSession,
) -> None:
    pending = await request_booking(
        authed_client, await make_quote(authed_client, listing, 10, 12), "race-c"
    )
    base = f"/v1/bookings/{pending.json()['id']}"

    approve, cancel = await _concurrent_posts(
        [(host_a, f"{base}/approve"), (driver_a, f"{base}/cancel")], auth_headers
    )

    assert cancel.status_code == 200, cancel.text
    assert approve.status_code in (200, 409), approve.text
    db_session.expire_all()
    booking = (await db_session.execute(select(Booking))).scalar_one()
    payment = (await db_session.execute(select(Payment))).scalar_one()
    assert booking.status is BookingStatus.CANCELLED
    assert payment.status.value == ("refunded" if approve.status_code == 200 else "failed")


@pytest.mark.parametrize(
    ("change", "value"),
    [
        ("state", ListingState.PAUSED),
        ("rental_eligibility", "unknown"),
    ],
)
async def test_approval_revalidates_listing_and_does_not_charge(
    authed_client: httpx.AsyncClient,
    authed_host_client: httpx.AsyncClient,
    listing: Listing,
    db_session: AsyncSession,
    change: str,
    value: object,
) -> None:
    pending = await request_booking(
        authed_client, await make_quote(authed_client, listing, 10, 12), f"reval-{change}"
    )
    setattr(listing, change, value)
    await db_session.commit()

    resp = await authed_host_client.post(f"/v1/bookings/{pending.json()['id']}/approve")

    assert resp.status_code == 422, resp.text
    db_session.expire_all()
    assert (await db_session.execute(select(Payment))).scalar_one().status.value == "pending"


async def test_approving_a_started_request_expires_it_without_charge(
    authed_client: httpx.AsyncClient,
    authed_host_client: httpx.AsyncClient,
    listing: Listing,
    db_session: AsyncSession,
    frozen_clock: dict[str, datetime],
) -> None:
    pending = await request_booking(
        authed_client, await make_quote(authed_client, listing, 10, 12), "late"
    )
    frozen_clock["now"] = at(10)

    resp = await authed_host_client.post(f"/v1/bookings/{pending.json()['id']}/approve")

    assert resp.status_code == 410, resp.text
    db_session.expire_all()
    assert (await db_session.execute(select(Booking))).scalar_one().status.value == "expired"
    assert (await db_session.execute(select(Payment))).scalar_one().status.value == "failed"


async def test_internal_expiration_expires_only_started_pending_requests(
    authed_client: httpx.AsyncClient,
    listing: Listing,
    db_session: AsyncSession,
    frozen_clock: dict[str, datetime],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stale_quote = await make_quote(authed_client, listing, 10, 12)
    stale = await request_booking(authed_client, stale_quote, "expire-stale")
    future_quote = await make_quote(authed_client, listing, 13, 14)
    future = await request_booking(authed_client, future_quote, "expire-future")
    confirmed_quote = await make_quote(authed_client, listing, 15, 16)
    confirmed = await book(authed_client, confirmed_quote, "expire-confirmed")
    assert stale.status_code == future.status_code == confirmed.status_code == 201
    monkeypatch.setattr(settings, "INTERNAL_API_KEY", "test-internal-key")
    frozen_clock["now"] = at(10)

    response = await authed_client.post(
        "/v1/bookings/expire-stale", headers={"X-Internal-Key": "test-internal-key"}
    )
    assert response.status_code == 200, response.text
    assert response.json() == {"expired": 1}
    db_session.expire_all()
    rows = (await db_session.execute(select(Booking).order_by(Booking.start_at))).scalars().all()
    payments = (await db_session.execute(select(Payment))).scalars().all()
    states = {row.id: row.status.value for row in rows}
    payment_states = {row.booking_id: row.status.value for row in payments}
    assert states == {
        UUID(stale.json()["id"]): "expired",
        UUID(future.json()["id"]): "pending",
        UUID(confirmed.json()["id"]): "confirmed",
    }
    assert payment_states[UUID(stale.json()["id"])] == "failed"
    assert payment_states[UUID(future.json()["id"])] == "pending"
    assert payment_states[UUID(confirmed.json()["id"])] == "paid"

    repeated = await authed_client.post(
        "/v1/bookings/expire-stale", headers={"X-Internal-Key": "test-internal-key"}
    )
    assert repeated.status_code == 200, repeated.text
    assert repeated.json() == {"expired": 0}


async def test_expiration_and_approval_at_deadline_never_charge(
    authed_client: httpx.AsyncClient,
    listing: Listing,
    host_a: User,
    auth_headers: Callable[[User], dict[str, str]],
    db_session: AsyncSession,
    frozen_clock: dict[str, datetime],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    qid = await make_quote(authed_client, listing, 10, 12)
    created = await request_booking(authed_client, qid, "deadline-race")
    assert created.status_code == 201, created.text
    booking_id = created.json()["id"]
    frozen_clock["now"] = at(10)
    monkeypatch.setattr(settings, "INTERNAL_API_KEY", "test-internal-key")

    def internal_headers(user: User) -> dict[str, str]:
        return {**auth_headers(user), "X-Internal-Key": "test-internal-key"}

    approval, sweep = await _concurrent_posts(
        [(host_a, f"/v1/bookings/{booking_id}/approve"), (host_a, "/v1/bookings/expire-stale")],
        internal_headers,
    )

    assert approval.status_code == 410, approval.text
    assert sweep.status_code == 200, sweep.text
    replay = await request_booking(authed_client, qid, "deadline-race")
    assert replay.status_code == 200, replay.text
    assert replay.json()["id"] == booking_id
    assert replay.json()["status"] == "expired"
    assert replay.json()["payment_status"] == "failed"
    assert len((await db_session.execute(select(Payment))).scalars().all()) == 1


async def test_internal_expiration_rejects_missing_and_invalid_keys(
    authed_client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "INTERNAL_API_KEY", "test-internal-key")
    missing = await authed_client.post("/v1/bookings/expire-stale")
    invalid = await authed_client.post(
        "/v1/bookings/expire-stale", headers={"X-Internal-Key": "wrong-key"}
    )
    assert missing.status_code == invalid.status_code == 401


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
    engine = create_async_engine(TEST_DATABASE_URL, connect_args=_test_database_connect_args())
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


async def test_concurrent_retries_create_a_single_booking_and_payment(
    authed_client: httpx.AsyncClient,
    listing: Listing,
    driver_a: User,
    auth_headers: Callable[[User], dict[str, str]],
    db_session: AsyncSession,
) -> None:
    qid = await make_quote(authed_client, listing, 10, 12)
    results = await _concurrent_posts(
        [(driver_a, "/v1/bookings"), (driver_a, "/v1/bookings")],
        auth_headers,
        payload={"quote_id": qid, "idempotency_key": "parallel-retry"},
    )

    assert sorted(result.status_code for result in results) == [200, 201]
    assert results[0].json()["id"] == results[1].json()["id"]
    assert len((await db_session.execute(select(Payment))).scalars().all()) == 1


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


async def test_db_constraint_rejects_driver_overlap_across_listings(
    db_session: AsyncSession,
    listing: Listing,
    make_listing: Callable[..., Awaitable[Listing]],
    host_b: User,
    driver_a: User,
) -> None:
    other_listing = await make_listing(host=host_b)
    for index, candidate in enumerate((listing, other_listing)):
        db_session.add(
            Booking(
                listing_id=candidate.id,
                driver_id=driver_a.id,
                start_at=at(10),
                end_at=at(12),
                status=BookingStatus.CONFIRMED,
                idempotency_key=f"driver-overlap-{index}",
            )
        )
        if index == 0:
            await db_session.commit()

    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()


async def test_db_constraint_protects_driver_during_active_hold(
    db_session: AsyncSession,
    listing: Listing,
    make_listing: Callable[..., Awaitable[Listing]],
    host_b: User,
    driver_a: User,
) -> None:
    other_listing = await make_listing(host=host_b)
    db_session.add(
        Booking(
            listing_id=listing.id,
            driver_id=driver_a.id,
            start_at=at(10),
            end_at=at(12),
            status=BookingStatus.HELD,
            idempotency_key="driver-held-overlap",
        )
    )
    await db_session.commit()
    db_session.add(
        Booking(
            listing_id=other_listing.id,
            driver_id=driver_a.id,
            start_at=at(10),
            end_at=at(12),
            status=BookingStatus.CONFIRMED,
            idempotency_key="driver-confirmed-overlap",
        )
    )

    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()


async def test_db_constraint_protects_listing_during_active_hold(
    db_session: AsyncSession,
    listing: Listing,
    driver_a: User,
    driver_b: User,
) -> None:
    db_session.add(
        Booking(
            listing_id=listing.id,
            driver_id=driver_a.id,
            start_at=at(10),
            end_at=at(12),
            status=BookingStatus.HELD,
            idempotency_key="listing-held-overlap",
        )
    )
    await db_session.commit()
    db_session.add(
        Booking(
            listing_id=listing.id,
            driver_id=driver_b.id,
            start_at=at(10),
            end_at=at(12),
            status=BookingStatus.CONFIRMED,
            idempotency_key="listing-confirmed-overlap",
        )
    )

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


@pytest.mark.parametrize(
    ("field", "value"),
    [("rental_eligibility", None), ("parking_right_type", "shared")],
)
async def test_request_that_could_never_be_approved_is_refused_up_front(
    authed_client: httpx.AsyncClient,
    listing: Listing,
    db_session: AsyncSession,
    field: str,
    value: str | None,
) -> None:
    qid = await make_quote(authed_client, listing, 10, 12)
    setattr(listing, field, value)
    await db_session.commit()

    response = await request_booking(authed_client, qid, "ineligible")

    assert response.status_code == 422, response.text
    assert (await db_session.execute(select(Booking))).scalars().all() == []


async def test_concurrent_approval_and_instant_booking_confirm_only_one(
    authed_client: httpx.AsyncClient,
    authed_client_b: httpx.AsyncClient,
    listing: Listing,
    host_a: User,
    driver_b: User,
    auth_headers: Callable[[User], dict[str, str]],
    db_session: AsyncSession,
) -> None:
    pending = await request_booking(
        authed_client, await make_quote(authed_client, listing, 10, 12), "race-d"
    )
    instant_quote = await make_quote(authed_client_b, listing, 11, 13)
    engine = create_async_engine(
        TEST_DATABASE_URL, pool_size=2, connect_args=_test_database_connect_args()
    )
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def per_request_session() -> AsyncGenerator[AsyncSession]:
        async with factory() as session:
            yield session

    app.dependency_overrides[get_session] = per_request_session
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            approve, instant = await asyncio.gather(
                client.post(
                    f"/v1/bookings/{pending.json()['id']}/approve", headers=auth_headers(host_a)
                ),
                client.post(
                    "/v1/bookings",
                    json={"quote_id": instant_quote, "idempotency_key": "race-e"},
                    headers=auth_headers(driver_b),
                ),
            )
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()

    assert (approve.status_code, instant.status_code) in {(200, 409), (409, 201)}, (
        approve.text,
        instant.text,
    )
    db_session.expire_all()
    statuses = [b.status for b in (await db_session.execute(select(Booking))).scalars()]
    assert statuses.count(BookingStatus.CONFIRMED) == 1
    paid = [
        p for p in (await db_session.execute(select(Payment))).scalars() if p.status.value == "paid"
    ]
    assert len(paid) == 1


async def test_booking_out_has_null_group_by_default(
    authed_client: httpx.AsyncClient, listing: Listing
) -> None:
    qid = await make_quote(authed_client, listing, 10, 12)
    resp = await book(authed_client, qid, "group-default")
    assert resp.status_code == 201, resp.text
    assert "booking_group_id" in resp.json()
    assert resp.json()["booking_group_id"] is None
