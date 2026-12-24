"""POST /v1/voice/resolve-destination with a fake place searcher (no AWS)."""

import asyncio
import json
import logging
from collections.abc import AsyncGenerator
from pathlib import Path

import httpx
import pytest

from services.ai_service.main import app
from services.ai_service.routes import voice
from services.ai_service.voice.places_client import PlaceCandidate, PlaceSearchError
from services.ai_service.voice.resolution_cache import ResolutionCache
from services.ai_service.voice.resolve import Resolution, ResolvedCandidate
from services.shared.auth import get_current_user
from services.shared.config import settings

FIXTURES = json.loads(
    (Path(__file__).parent / "fixtures" / "location_places_samples.json").read_text(
        encoding="utf-8"
    )
)
URL = "/v1/voice/resolve-destination"
SAID = "רחוב בוגרשוב"


def fixture_candidates(query: str) -> list[PlaceCandidate]:
    return [
        PlaceCandidate(
            title=item["Title"],
            label=item["Address"]["Label"],
            place_type=item["PlaceType"],
            lat=item["Position"][1],
            lon=item["Position"][0],
        )
        for item in FIXTURES[query]
    ]


class FakeSearcher:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.calls = 0

    async def search(
        self, text: str, bias_lat: float, bias_lon: float, max_results: int = 5
    ) -> list[PlaceCandidate]:
        self.calls += 1
        if self.fail:
            raise PlaceSearchError("amazon said בוגרשוב is bad")
        return fixture_candidates(SAID)


@pytest.fixture(autouse=True)
def fresh_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(voice, "_resolution_cache", ResolutionCache(ttl_s=60, max_items=10))


@pytest.fixture
def searcher() -> FakeSearcher:
    return FakeSearcher()


@pytest.fixture
async def client(
    searcher: FakeSearcher, monkeypatch: pytest.MonkeyPatch
) -> AsyncGenerator[httpx.AsyncClient]:
    monkeypatch.setattr(settings, "VOICE_RESOLVE_ENABLED", True)
    app.dependency_overrides[voice.get_place_searcher] = lambda: searcher
    app.dependency_overrides[get_current_user] = lambda: object()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c
    app.dependency_overrides.clear()


def assert_unavailable(r: httpx.Response) -> None:
    """The retryable error every client handles, with an id to look up in the logs."""
    assert r.status_code == 503
    error = r.json()["error"]
    assert error["code"] == "VOICE_TRANSCRIPTION_UNAVAILABLE"
    assert error["details"]["request_id"].startswith("voice-")
    assert "בוגרשוב" not in r.text


async def test_disabled_flag_returns_503_and_does_not_search(
    client: httpx.AsyncClient, searcher: FakeSearcher, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "VOICE_RESOLVE_ENABLED", False)
    assert_unavailable(await client.post(URL, json={"text": SAID}))
    assert searcher.calls == 0


async def test_requires_login(searcher: FakeSearcher, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "VOICE_RESOLVE_ENABLED", True)
    app.dependency_overrides[voice.get_place_searcher] = lambda: searcher
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as c:
            assert (await c.post(URL, json={"text": SAID})).status_code == 401
    finally:
        app.dependency_overrides.clear()


async def test_resolves_street_and_returns_request_id(client: httpx.AsyncClient) -> None:
    r = await client.post(URL, json={"text": SAID})
    assert r.status_code == 200
    body = r.json()
    assert body["source"] == "snapped"
    assert body["request_id"].startswith("voice-")


@pytest.mark.parametrize("text", ["", "א" * 201])
async def test_validation(client: httpx.AsyncClient, text: str) -> None:
    assert (await client.post(URL, json={"text": text})).status_code == 422


async def test_search_failure_returns_503(
    client: httpx.AsyncClient, searcher: FakeSearcher
) -> None:
    searcher.fail = True
    assert_unavailable(await client.post(URL, json={"text": SAID}))


async def test_timeout_returns_503(
    client: httpx.AsyncClient, searcher: FakeSearcher, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def hang(*_args: object) -> list[PlaceCandidate]:
        await asyncio.sleep(60)
        return []

    monkeypatch.setattr(searcher, "search", hang)
    monkeypatch.setattr(settings, "VOICE_TIMEOUT_SECONDS", 0.01)
    assert_unavailable(await client.post(URL, json={"text": SAID}))


async def test_second_identical_request_hits_cache(
    client: httpx.AsyncClient, searcher: FakeSearcher
) -> None:
    first = await client.post(URL, json={"text": SAID})
    second = await client.post(URL, json={"text": SAID})
    assert first.status_code == second.status_code == 200
    assert searcher.calls == 1
    assert first.json()["request_id"] != second.json()["request_id"]


async def test_cached_answer_is_a_copy(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    candidate = ResolvedCandidate(label="הרצל 5, חולון", latitude=32.02, longitude=34.775)
    answer = Resolution(status="ambiguous", confidence="low", candidates=[candidate])

    async def resolve(*_args: object) -> Resolution:
        return answer

    monkeypatch.setattr(voice, "resolve_destination", resolve)
    first = await client.post(URL, json={"text": SAID})
    # Whoever still holds the answer may change it; the next driver must not see that.
    answer.candidates[0].label = "changed"
    answer.candidates.clear()
    second = await client.post(URL, json={"text": SAID})
    assert second.json()["candidates"] == first.json()["candidates"]
    assert second.json()["candidates"][0]["label"] == "הרצל 5, חולון"


async def test_logs_never_contain_destination_text(
    client: httpx.AsyncClient, searcher: FakeSearcher, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    assert (await client.post(URL, json={"text": SAID})).status_code == 200
    searcher.fail = True
    assert (await client.post(URL, json={"text": "רחוב בוגרשוב 5"})).status_code == 503
    # Without the warning the check below would prove nothing.
    warnings = [r for r in caplog.records if r.name == voice.logger.name]
    assert [r.levelno for r in warnings] == [logging.WARNING]
    assert "request_id=voice-" in warnings[0].getMessage()
    for record in caplog.records:
        # The traceback, `extra` fields and unformatted arguments reach log handlers too.
        everything = (record.getMessage(), record.args, record.exc_info, record.__dict__)
        assert "בוגרשוב" not in str(everything) + repr(everything)


async def test_answer_after_a_failed_repeat_search_is_served_but_not_cached(
    client: httpx.AsyncClient, searcher: FakeSearcher, monkeypatch: pytest.MonkeyPatch
) -> None:
    holon = PlaceCandidate("raw", "הרצל 5, חולון, ישראל", "PointAddress", 32.02, 34.775)

    async def search(text: str, *_args: object) -> list[PlaceCandidate]:
        searcher.calls += 1
        if text != "הרצל 5":
            raise PlaceSearchError("place search failed")
        return [holon]

    monkeypatch.setattr(searcher, "search", search)
    for calls in (2, 4):
        r = await client.post(URL, json={"text": "הרצל 5"})
        assert (r.status_code, r.json()["label"]) == (200, "הרצל 5, חולון")
        assert set(r.json()) == {*Resolution.model_fields, "request_id"}
        assert searcher.calls == calls


async def test_out_of_area_guess_after_a_failed_repeat_search_returns_503(
    client: httpx.AsyncClient, searcher: FakeSearcher, monkeypatch: pytest.MonkeyPatch
) -> None:
    haifa = PlaceCandidate("raw", "הרצל 5, חיפה, ישראל", "PointAddress", 32.81, 35.0)

    async def search(text: str, *_args: object) -> list[PlaceCandidate]:
        if text != "הרצל 5":
            raise PlaceSearchError("place search failed")
        return [haifa]

    monkeypatch.setattr(searcher, "search", search)
    assert_unavailable(await client.post(URL, json={"text": "הרצל 5"}))
