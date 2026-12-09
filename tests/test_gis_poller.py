from datetime import UTC, datetime

import httpx
import pytest

from scripts.poll_gis import POLL_INTERVAL_SECONDS, _required, poll_once, poll_with_retry


async def test_poll_once_calls_protected_ingest_endpoint() -> None:
    seen: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"lots_upserted": 94, "snapshots_created": 94})

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        result = await poll_once(client, "https://lots.test/v1/lots/ingest", "secret")
    assert result == {"lots_upserted": 94, "snapshots_created": 94}
    assert seen[0].headers["x-internal-key"] == "secret"
    assert seen[0].headers["x-collection-cycle-id"]
    assert seen[0].headers["x-scheduled-at"]
    assert POLL_INTERVAL_SECONDS == 600


async def test_poll_retry_can_reuse_cycle_identity() -> None:
    seen: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"snapshots_created": 1})

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        for _ in range(2):
            await poll_once(
                client,
                "https://lots.test/v1/lots/ingest",
                "secret",
                cycle_id="cycle-1",
            )
    assert [request.headers["x-collection-cycle-id"] for request in seen] == [
        "cycle-1",
        "cycle-1",
    ]


async def test_retry_after_transient_failure_keeps_scheduled_cycle(monkeypatch) -> None:
    import scripts.poll_gis as poller

    seen: list[str] = []
    delays: list[float] = []

    def respond(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers["x-collection-cycle-id"])
        if len(seen) == 1:
            return httpx.Response(502)
        return httpx.Response(200, json={"snapshots_created": 94})

    async def sleep(delay: float) -> None:
        delays.append(delay)

    monkeypatch.setattr(poller.asyncio, "sleep", sleep)
    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        result = await poll_with_retry(
            client,
            "https://lots.test/v1/lots/ingest",
            "secret",
            cycle_id="cycle-retry",
            scheduled_at=datetime.now(UTC),
        )
    assert result["snapshots_created"] == 94
    assert seen == ["cycle-retry", "cycle-retry"]
    assert delays == [2]


def test_required_rejects_missing_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GIS_INGEST_URL", raising=False)
    with pytest.raises(RuntimeError, match="GIS_INGEST_URL"):
        _required("GIS_INGEST_URL")
