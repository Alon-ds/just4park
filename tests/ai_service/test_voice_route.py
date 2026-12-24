import asyncio
from collections.abc import AsyncGenerator

import httpx
import pytest

from services.ai_service.main import app
from services.ai_service.routes import voice
from services.ai_service.voice.provider import TranscriptionError
from services.shared.auth import get_current_user
from services.shared.config import settings


class FakeTranscriber:
    def __init__(self) -> None:
        self.mode = "ok"

    async def transcribe(self, audio: bytes, content_type: str, language: str) -> str:
        if self.mode == "fail":
            raise TranscriptionError("boom")
        if self.mode == "slow":
            await asyncio.sleep(5)
        return "  תמצא לי חניה ליד שרונה " if self.mode == "ok" else ""


@pytest.fixture
def fake() -> FakeTranscriber:
    return FakeTranscriber()


@pytest.fixture
async def client(
    fake: FakeTranscriber, monkeypatch: pytest.MonkeyPatch
) -> AsyncGenerator[httpx.AsyncClient]:
    monkeypatch.setattr(settings, "VOICE_TRANSCRIPTION_ENABLED", True)
    app.dependency_overrides[voice.get_transcriber] = lambda: fake
    app.dependency_overrides[get_current_user] = lambda: object()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c
    app.dependency_overrides.clear()


def _post(
    c: httpx.AsyncClient,
    data: bytes = b"audio",
    mime: str = "audio/webm;codecs=opus",
    lang: str = "he-IL",
):
    return c.post(
        "/v1/voice/transcriptions", files={"audio": ("a.webm", data, mime)}, data={"language": lang}
    )


async def test_valid_audio(client: httpx.AsyncClient) -> None:
    r = await _post(client)
    assert r.status_code == 200
    body = r.json()
    assert body["transcript"] == "תמצא לי חניה ליד שרונה"
    assert body["language"] == "he-IL"
    assert body["request_id"].startswith("voice-")


async def test_invalid_mime(client: httpx.AsyncClient) -> None:
    assert (await _post(client, mime="text/plain")).status_code == 415


async def test_oversized(client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "VOICE_MAX_AUDIO_BYTES", 10)
    assert (await _post(client, data=b"x" * 11)).status_code == 413


async def test_empty_audio(client: httpx.AsyncClient) -> None:
    assert (await _post(client, data=b"")).status_code == 400


async def test_unsupported_language(client: httpx.AsyncClient) -> None:
    assert (await _post(client, lang="fr-FR")).status_code == 400


async def test_provider_failure_is_safe(client: httpx.AsyncClient, fake: FakeTranscriber) -> None:
    fake.mode = "fail"
    r = await _post(client)
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "VOICE_TRANSCRIPTION_UNAVAILABLE"
    assert "boom" not in r.text


async def test_provider_timeout(
    client: httpx.AsyncClient, fake: FakeTranscriber, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "VOICE_TIMEOUT_SECONDS", 0.05)
    fake.mode = "slow"
    assert (await _post(client)).status_code == 503


async def test_empty_transcript(client: httpx.AsyncClient, fake: FakeTranscriber) -> None:
    fake.mode = "blank"
    assert (await _post(client)).status_code == 422


async def test_feature_flag_disabled(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "VOICE_TRANSCRIPTION_ENABLED", False)
    r = await _post(client)
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "VOICE_TRANSCRIPTION_UNAVAILABLE"


async def test_requires_auth() -> None:
    app.dependency_overrides.clear()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        assert (await _post(c)).status_code == 401


def test_voice_is_rate_limited_like_ai() -> None:
    from services.shared.middleware import AI_PREFIXES

    assert "/v1/voice" in AI_PREFIXES


async def test_rate_limit_applies_outside_dev_and_test(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from services.shared import middleware

    monkeypatch.setattr(settings, "ENV", "prod")
    monkeypatch.setattr(middleware, "AI_RATE_LIMIT", 2)
    middleware._buckets.clear()
    try:
        codes = [(await _post(client)).status_code for _ in range(3)]
    finally:
        middleware._buckets.clear()
    assert codes == [200, 200, 429]


async def test_logs_never_contain_audio_or_transcript(
    client: httpx.AsyncClient, fake: FakeTranscriber, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("DEBUG")
    await _post(client, data=b"SECRET-AUDIO-BYTES")
    fake.mode = "fail"
    await _post(client, data=b"SECRET-AUDIO-BYTES")
    assert "SECRET-AUDIO-BYTES" not in caplog.text
    assert "שרונה" not in caplog.text


async def test_audio_is_not_written_to_disk(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    import tempfile

    def forbidden(*args: object, **kwargs: object) -> None:
        raise AssertionError("voice endpoint must not create temp files")

    monkeypatch.setattr(tempfile, "NamedTemporaryFile", forbidden)
    monkeypatch.setattr(tempfile, "mkstemp", forbidden)
    assert (await _post(client)).status_code == 200
