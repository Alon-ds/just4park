from collections.abc import AsyncGenerator, Awaitable, Callable
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from services.public_lots_service.main import app
from services.public_lots_service.routes import lots as lots_routes
from services.public_lots_service.services.routing_policy import routing_policy
from services.public_lots_service.services.search_singleflight import SearchReplay
from services.shared.models import LotStatus, OccupancySnapshot, PublicLot, User

CENTER = (32.0853, 34.7818)


@pytest.fixture(autouse=True)
def fresh_routing_policy():
    """Provider limits and the client are process-wide; keep tests independent."""
    routing_policy.reset()


@pytest.fixture(autouse=True)
def fresh_search_replay(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep process-local idempotency state independent across test cases."""
    monkeypatch.setattr(lots_routes, "search_replay", SearchReplay())
    yield
    routing_policy.reset()


@pytest.fixture
async def user(make_user: Callable[..., Awaitable[User]]) -> User:
    return await make_user()


@pytest.fixture
async def authed_client(
    authed_client_factory: Callable[..., httpx.AsyncClient], user: User
) -> AsyncGenerator[httpx.AsyncClient]:
    async with authed_client_factory(app, user) as client:
        yield client


@pytest.fixture
async def anon_client(
    async_client: Callable[..., httpx.AsyncClient],
) -> AsyncGenerator[httpx.AsyncClient]:
    async with async_client(app) as client:
        yield client


async def add_lot(
    session: AsyncSession,
    lot_id: str,
    lat: float,
    lon: float,
    *,
    tariff_day: float | None = 20.0,
    city: str = "tel_aviv",
) -> PublicLot:
    lot = PublicLot(
        id=lot_id,
        source_id=lot_id,
        name=f"Lot {lot_id}",
        lat=lat,
        lon=lon,
        status=LotStatus.UNKNOWN,
        city=city,
        tariff_day=tariff_day,
        tariff_night=10.0,
    )
    session.add(lot)
    await session.flush()
    return lot


async def add_snapshot(
    session: AsyncSession,
    lot_id: str,
    *,
    minutes_ago: float,
    status: LotStatus = LotStatus.AVAILABLE,
    confidence: float = 1.0,
) -> None:
    ts = datetime.now(UTC) - timedelta(minutes=minutes_ago)
    session.add(
        OccupancySnapshot(
            lot_id=lot_id,
            observed_at=ts,
            fetched_at=ts,
            status=status,
            confidence=confidence,
            source="live",
        )
    )
    await session.flush()


@pytest.fixture
async def seeded_lots(db_session: AsyncSession) -> list[str]:
    """Three lots near Dizengoff Center + one far away in Haifa."""
    await add_lot(db_session, "near", 32.0853, 34.7818, tariff_day=10)
    await add_lot(db_session, "mid", 32.0900, 34.7818, tariff_day=30)  # ~520 m
    await add_lot(db_session, "edge", 32.0940, 34.7818, tariff_day=20)  # ~1 km+
    await add_lot(db_session, "far", 32.7940, 34.9896, tariff_day=5)
    await add_snapshot(db_session, "near", minutes_ago=2, status=LotStatus.LIMITED)
    await add_snapshot(db_session, "mid", minutes_ago=3, status=LotStatus.AVAILABLE)
    await add_snapshot(db_session, "edge", minutes_ago=1, status=LotStatus.AVAILABLE)
    await add_snapshot(db_session, "far", minutes_ago=1, status=LotStatus.AVAILABLE)
    await db_session.commit()
    return ["near", "mid", "edge", "far"]
