"""In-process stack: the 4 FastAPI apps on the test DB, one real session per request."""

from collections.abc import AsyncGenerator, Callable
from dataclasses import dataclass

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

import services.shared.models  # noqa: F401  (register all tables on Base.metadata)
from services.ai_service.main import app as ai_app
from services.marketplace_service.main import app as marketplace_app
from services.public_lots_service.main import app as lots_app
from services.shared.config import settings
from services.shared.database import Base, get_session
from services.user_service.main import app as user_app
from tests.conftest import (
    TEST_DATABASE_URL,
    _validate_test_url_configuration,
    assert_disposable_test_database,
    _test_database_connect_args,
)

INTERNAL_KEY = "integration-internal-key"
# Default service URLs from Settings -> the app that serves them.
PORT_TO_APP = {"8001": user_app, "8002": lots_app, "8003": marketplace_app}


class DispatchTransport(httpx.AsyncBaseTransport):
    """Routes the ai-service's downstream calls (by Settings base URL port) to in-process apps."""

    def __init__(self) -> None:
        self._transports = {port: httpx.ASGITransport(app=app) for port, app in PORT_TO_APP.items()}

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        return await self._transports[str(request.url.port)].handle_async_request(request)


@dataclass
class Services:
    user: httpx.AsyncClient
    lots: httpx.AsyncClient
    marketplace: httpx.AsyncClient
    ai: httpx.AsyncClient
    session_factory: async_sessionmaker[AsyncSession]
    ai_transport: DispatchTransport

    async def login(self, email: str, roles: list[str] | None = None) -> dict[str, str]:
        """dev-login through the user-service; returns Authorization headers."""
        resp = await self.user.post(
            "/auth/dev-login", json={"email": email, "roles": roles or ["driver"]}
        )
        assert resp.status_code == 200, resp.text
        return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _client(app: FastAPI) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


@pytest.fixture
async def services_up(monkeypatch: pytest.MonkeyPatch) -> AsyncGenerator[Services]:
    _validate_test_url_configuration()
    monkeypatch.setattr(settings, "ENV", "dev")
    monkeypatch.setattr(settings, "INTERNAL_API_KEY", INTERNAL_KEY)
    engine: AsyncEngine = create_async_engine(
        TEST_DATABASE_URL, connect_args=_test_database_connect_args()
    )
    async with engine.begin() as conn:
        await assert_disposable_test_database(conn)
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def per_request_session() -> AsyncGenerator[AsyncSession]:
        async with factory() as session:
            yield session

    apps = [user_app, lots_app, marketplace_app, ai_app]
    for app in apps:
        app.dependency_overrides[get_session] = per_request_session
    clients = [_client(app) for app in apps]
    try:
        yield Services(
            user=clients[0],
            lots=clients[1],
            marketplace=clients[2],
            ai=clients[3],
            session_factory=factory,
            ai_transport=DispatchTransport(),
        )
    finally:
        for client in clients:
            await client.aclose()
        for app in apps:
            app.dependency_overrides.clear()
        async with engine.begin() as conn:
            await assert_disposable_test_database(conn)
            await conn.run_sync(Base.metadata.drop_all)
        await engine.dispose()


@pytest.fixture
def stub_gis(monkeypatch: pytest.MonkeyPatch) -> Callable[[list], None]:
    """Replace the public-lots GIS fetch with fixture lots."""

    def install(raws: list) -> None:
        async def fake_fetch() -> list:
            return raws

        monkeypatch.setattr("services.public_lots_service.routes.lots.fetch_layer_970", fake_fetch)

    return install
