import importlib

import pytest
from httpx import ASGITransport, AsyncClient

from services.user_service.main import app


@pytest.mark.asyncio
async def test_health_reports_db_status(monkeypatch: pytest.MonkeyPatch):
    """A healthy database gets an HTTP success, not just a healthy JSON body."""

    async def available() -> bool:
        return True

    monkeypatch.setattr("services.shared.middleware.check_db", available)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "service": "user-service", "db": "up"}


@pytest.mark.asyncio
async def test_database_health_failure_logs_type_without_exception_details(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    from services.shared import middleware

    class FailingSession:
        async def execute(self, statement: object) -> None:
            raise ConnectionError("password=synthetic-secret")

    async def failing_session():
        yield FailingSession()

    monkeypatch.setattr(middleware, "get_session", failing_session)

    assert not await middleware.check_db()
    assert "ConnectionError" in caplog.text
    assert "synthetic-secret" not in caplog.text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("module_path", "service"),
    [
        ("services.user_service.main", "user-service"),
        ("services.public_lots_service.main", "public-lots-service"),
        ("services.marketplace_service.main", "marketplace-service"),
        ("services.ai_service.main", "ai-service"),
        ("services.appeals_service.main", "appeals-service"),
    ],
)
async def test_unavailable_database_returns_http_503(
    monkeypatch: pytest.MonkeyPatch, module_path: str, service: str
) -> None:
    """Deploy should not accept a database-disconnected service as ready."""

    async def unavailable() -> bool:
        return False

    monkeypatch.setattr("services.shared.middleware.check_db", unavailable)
    module = importlib.import_module(module_path)
    async with AsyncClient(
        transport=ASGITransport(app=module.app), base_url="http://test"
    ) as client:
        resp = await client.get("/health")
    assert resp.status_code == 503
    assert resp.json() == {"status": "degraded", "service": service, "db": "down"}


@pytest.mark.asyncio
async def test_cors_headers_in_dev():
    """Dev mode returns CORS headers for localhost:5173."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.options(
            "/health",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert resp.headers.get("access-control-allow-origin") == "http://localhost:5173"
