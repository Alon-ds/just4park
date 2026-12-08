from collections.abc import AsyncGenerator, Awaitable, Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from services.marketplace_service.main import app
from services.marketplace_service.services import clock
from services.shared.config import settings
from services.shared.models import AvailabilityWindow, Listing, ListingState, PackageType, User

# A fixed day well in the future relative to the real clock; tests move the clock explicitly.
DAY = datetime(2030, 1, 1, tzinfo=UTC)
CENTER = (32.0853, 34.7818)


def at(hour: int, day: int = 0) -> datetime:
    return DAY + timedelta(days=day, hours=hour)


@pytest.fixture(autouse=True)
def enable_request_booking(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "MARKETPLACE_REQUEST_BOOKING_ENABLED", True)


@pytest.fixture(autouse=True)
def frozen_clock(monkeypatch: pytest.MonkeyPatch) -> dict[str, datetime]:
    state = {"now": DAY - timedelta(days=1)}
    monkeypatch.setattr(clock, "utcnow", lambda: state["now"])
    return state


@pytest.fixture
async def host_a(make_user: Callable[..., Awaitable[User]]) -> User:
    return await make_user(email="host-a@example.com", roles=["driver", "host"])


@pytest.fixture
async def host_b(make_user: Callable[..., Awaitable[User]]) -> User:
    return await make_user(email="host-b@example.com", roles=["driver", "host"])


@pytest.fixture
async def driver_a(make_user: Callable[..., Awaitable[User]]) -> User:
    return await make_user(email="driver-a@example.com")


@pytest.fixture
async def driver_b(make_user: Callable[..., Awaitable[User]]) -> User:
    return await make_user(email="driver-b@example.com")


@pytest.fixture
async def authed_host_client(
    authed_client_factory: Callable[..., httpx.AsyncClient], host_a: User
) -> AsyncGenerator[httpx.AsyncClient]:
    async with authed_client_factory(app, host_a) as client:
        yield client


@pytest.fixture
async def authed_host_b_client(
    authed_client_factory: Callable[..., httpx.AsyncClient], host_b: User
) -> AsyncGenerator[httpx.AsyncClient]:
    async with authed_client_factory(app, host_b) as client:
        yield client


@pytest.fixture
async def authed_client(
    authed_client_factory: Callable[..., httpx.AsyncClient], driver_a: User
) -> AsyncGenerator[httpx.AsyncClient]:
    async with authed_client_factory(app, driver_a) as client:
        yield client


@pytest.fixture
async def authed_client_b(
    authed_client_factory: Callable[..., httpx.AsyncClient], driver_b: User
) -> AsyncGenerator[httpx.AsyncClient]:
    async with authed_client_factory(app, driver_b) as client:
        yield client


@pytest.fixture
async def make_listing(db_session: AsyncSession, host_a: User) -> Callable[..., Awaitable[Listing]]:
    async def make(
        *,
        host: User | None = None,
        lat: float = CENTER[0],
        lon: float = CENTER[1],
        package: PackageType = PackageType.HOURLY,
        price: str = "15.00",
        start_at: datetime | None = None,
        end_at: datetime | None = None,
        state: ListingState = ListingState.ACTIVE,
        **extra: Any,
    ) -> Listing:
        listing = Listing(
            host_id=(host or host_a).id,
            lat=lat,
            lon=lon,
            access_type="gate_code",
            parking_right_type="owned",
            rental_eligibility="permitted",
            state=state,
            **extra,
        )
        db_session.add(listing)
        await db_session.flush()
        db_session.add(
            AvailabilityWindow(
                listing_id=listing.id,
                start_at=start_at or at(0),
                end_at=end_at or at(0, day=1),
                package_type=package,
                price=Decimal(price),
            )
        )
        await db_session.commit()
        return listing

    return make


@pytest.fixture
async def listing(make_listing: Callable[..., Awaitable[Listing]]) -> Listing:
    return await make_listing()


def iso(dt: datetime) -> str:
    return dt.isoformat()


async def quote(
    client: httpx.AsyncClient, listing_id: Any, start: datetime, end: datetime
) -> httpx.Response:
    return await client.post(
        "/v1/quotes",
        json={"listing_id": str(listing_id), "start_at": iso(start), "end_at": iso(end)},
    )


async def book(client: httpx.AsyncClient, quote_id: str, key: str) -> httpx.Response:
    return await client.post("/v1/bookings", json={"quote_id": quote_id, "idempotency_key": key})
