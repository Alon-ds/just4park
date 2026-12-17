import asyncio
import uuid
from collections.abc import AsyncGenerator
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from services.ai_service.routes import voice
from services.ai_service.voice import stt
from services.ai_service.voice.stt import (
    AwsTranscribeSpeechToText,
    DisabledSpeechToText,
    SpeechToText,
    get_speech_to_text,
)
from services.shared.auth import get_current_user
from services.shared.config import settings
from services.shared.errors import AppError, register_error_handlers

HEBREW = "תמצא לי חניה ליד שרונה"
WEBM = b"\x1a\x45\xdf\xa3" + b"\x00" * 64
MP4 = b"\x00\x00\x00\x20ftypisom" + b"\x00" * 64


class FakeStt:
    def __init__(self, text: str = HEBREW, delay: float = 0, error: AppError | None = None) -> None:
        self.text, self.delay, self.error = text, delay, error
        self.calls: list[tuple[int, str, str]] = []

    async def transcribe(self, audio: bytes, media_format: str, language: str) -> str:
        self.calls.append((len(audio), media_format, language))
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.error:
            raise self.error
        return self.text


@pytest.fixture(autouse=True)
def _reset_limiter() -> None:
    stt.rate_limiter.reset()


@pytest.fixture
def fake_stt() -> FakeStt:
    return FakeStt()


@pytest.fixture
async def client(fake_stt: FakeStt) -> AsyncGenerator[httpx.AsyncClient]:
    app = FastAPI()
    register_error_handlers(app)
    app.include_router(voice.router)
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=uuid.uuid4())
    app.dependency_overrides[get_speech_to_text] = lambda: fake_stt
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c


def upload(
    data: bytes = WEBM, content_type: str = "audio/webm;codecs=opus", **form: str
) -> dict[str, Any]:
    return {"files": {"audio": ("rec.webm", data, content_type)}, "data": form}


async def test_returns_transcript(client: httpx.AsyncClient, fake_stt: FakeStt) -> None:
    resp = await client.post("/v1/voice/transcribe", **upload(duration_ms="3400"))
    assert resp.status_code == 200
    assert resp.json() == {"transcript": HEBREW, "language": "he-IL", "duration_ms": 3400}
    assert fake_stt.calls == [(len(WEBM), "webm", "he-IL")]


async def test_accepts_safari_mp4(client: httpx.AsyncClient, fake_stt: FakeStt) -> None:
    resp = await client.post("/v1/voice/transcribe", **upload(MP4, "audio/mp4"))
    assert resp.status_code == 200
    assert fake_stt.calls[0][1] == "mp4"


async def test_rejects_unsupported_type(client: httpx.AsyncClient) -> None:
    resp = await client.post("/v1/voice/transcribe", **upload(content_type="text/plain"))
    assert resp.status_code == 415
    assert resp.json()["error"]["code"] == "VOICE_UNSUPPORTED_MEDIA"


async def test_rejects_content_that_is_not_the_declared_container(
    client: httpx.AsyncClient,
) -> None:
    resp = await client.post("/v1/voice/transcribe", **upload(b"not audio at all"))
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "VOICE_INVALID_AUDIO"


async def test_rejects_empty_file(client: httpx.AsyncClient) -> None:
    resp = await client.post("/v1/voice/transcribe", **upload(b""))
    assert resp.status_code == 400


async def test_rejects_oversized_file(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch, fake_stt: FakeStt
) -> None:
    monkeypatch.setattr(settings, "VOICE_MAX_AUDIO_BYTES", 1_000)
    resp = await client.post("/v1/voice/transcribe", **upload(WEBM + b"\x00" * 2_000))
    assert resp.status_code == 413
    assert resp.json()["error"]["code"] == "VOICE_AUDIO_TOO_LARGE"
    assert fake_stt.calls == []


async def test_rejects_recording_longer_than_limit(client: httpx.AsyncClient) -> None:
    resp = await client.post("/v1/voice/transcribe", **upload(duration_ms="25000"))
    assert resp.status_code == 413


async def test_rejects_unsupported_language(client: httpx.AsyncClient) -> None:
    resp = await client.post("/v1/voice/transcribe", **upload(language="fr-FR"))
    assert resp.status_code == 400


async def test_no_speech_maps_to_422(client: httpx.AsyncClient, fake_stt: FakeStt) -> None:
    fake_stt.error = AppError("VOICE_NO_SPEECH", "No speech was detected", 422)
    resp = await client.post("/v1/voice/transcribe", **upload())
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "VOICE_NO_SPEECH"


async def test_timeout_maps_to_504(
    client: httpx.AsyncClient, fake_stt: FakeStt, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "VOICE_TIMEOUT_SECONDS", 0.05)
    fake_stt.delay = 1
    resp = await client.post("/v1/voice/transcribe", **upload())
    assert resp.status_code == 504
    assert resp.json()["error"]["code"] == "VOICE_TIMEOUT"


async def test_rate_limit_per_user(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "VOICE_REQUESTS_PER_USER_PER_MINUTE", 2)
    app = client._transport.app  # type: ignore[attr-defined]
    same_user = SimpleNamespace(id=uuid.uuid4())
    app.dependency_overrides[get_current_user] = lambda: same_user
    codes = [(await client.post("/v1/voice/transcribe", **upload())).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


async def test_requires_authentication() -> None:
    app = FastAPI()
    register_error_handlers(app)
    app.include_router(voice.router)
    app.dependency_overrides[get_speech_to_text] = lambda: FakeStt()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        resp = await c.post("/v1/voice/transcribe", **upload())
    assert resp.status_code == 401


async def test_disabled_provider_is_unavailable() -> None:
    with pytest.raises(AppError) as exc:
        await DisabledSpeechToText().transcribe(WEBM, "webm", "he-IL")
    assert exc.value.status == 503


def test_provider_defaults_to_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "VOICE_ENABLED", True)
    monkeypatch.setattr(settings, "VOICE_STT_PROVIDER", "aws_transcribe")
    monkeypatch.setattr(settings, "VOICE_S3_BUCKET", "")
    monkeypatch.setattr(settings, "S3_DATA_BUCKET", "")
    assert isinstance(get_speech_to_text(), DisabledSpeechToText)
    monkeypatch.setattr(settings, "VOICE_S3_BUCKET", "bucket")
    assert isinstance(get_speech_to_text(), AwsTranscribeSpeechToText)
    monkeypatch.setattr(settings, "VOICE_ENABLED", False)
    assert isinstance(get_speech_to_text(), DisabledSpeechToText)


class FakeS3:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def put_object(self, Bucket: str, Key: str, Body: bytes, **_: Any) -> None:  # noqa: N803
        self.objects[Key] = Body

    def delete_object(self, Bucket: str, Key: str) -> None:  # noqa: N803
        self.objects.pop(Key, None)


class FakeTranscribe:
    def __init__(self, statuses: list[str]) -> None:
        self.statuses = statuses
        self.started: dict[str, Any] = {}
        self.deleted: list[str] = []

    def start_transcription_job(self, **kwargs: Any) -> None:
        self.started = kwargs

    def get_transcription_job(self, TranscriptionJobName: str) -> dict[str, Any]:  # noqa: N803
        status = self.statuses.pop(0) if len(self.statuses) > 1 else self.statuses[0]
        job: dict[str, Any] = {"TranscriptionJobStatus": status}
        if status == "COMPLETED":
            job["Transcript"] = {"TranscriptFileUri": "https://transcripts.test/out.json"}
        return {"TranscriptionJob": job}

    def delete_transcription_job(self, TranscriptionJobName: str) -> None:  # noqa: N803
        self.deleted.append(TranscriptionJobName)


def _provider(transcribe: FakeTranscribe, s3: FakeS3, transcript: str) -> AwsTranscribeSpeechToText:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"results": {"transcripts": [{"transcript": transcript}]}})

    return AwsTranscribeSpeechToText(
        "bucket",
        "voice-tmp/",
        "us-east-1",
        transcribe_client=transcribe,
        s3_client=s3,
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )


async def test_transcribe_provider_returns_text_and_deletes_audio(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(stt, "POLL_INTERVAL_SECONDS", 0)
    s3, transcribe = FakeS3(), FakeTranscribe(["IN_PROGRESS", "COMPLETED"])
    text = await _provider(transcribe, s3, HEBREW).transcribe(WEBM, "webm", "he-IL")
    assert text == HEBREW
    assert transcribe.started["LanguageCode"] == "he-IL"
    assert transcribe.started["MediaFormat"] == "webm"
    assert s3.objects == {}
    assert len(transcribe.deleted) == 1


async def test_transcribe_provider_cleans_up_after_failed_job(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(stt, "POLL_INTERVAL_SECONDS", 0)
    s3, transcribe = FakeS3(), FakeTranscribe(["FAILED"])
    with pytest.raises(AppError) as exc:
        await _provider(transcribe, s3, HEBREW).transcribe(WEBM, "webm", "he-IL")
    assert exc.value.status == 503
    assert s3.objects == {}
    assert len(transcribe.deleted) == 1


async def test_transcribe_provider_blank_transcript_is_no_speech(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(stt, "POLL_INTERVAL_SECONDS", 0)
    s3, transcribe = FakeS3(), FakeTranscribe(["COMPLETED"])
    with pytest.raises(AppError) as exc:
        await _provider(transcribe, s3, "  ").transcribe(WEBM, "webm", "he-IL")
    assert exc.value.status == 422
    assert s3.objects == {}


async def test_transcribe_provider_cleans_up_when_cancelled_by_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(stt, "POLL_INTERVAL_SECONDS", 0.01)
    s3, transcribe = FakeS3(), FakeTranscribe(["IN_PROGRESS"])
    provider: SpeechToText = _provider(transcribe, s3, HEBREW)
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(provider.transcribe(WEBM, "webm", "he-IL"), 0.1)
    await asyncio.sleep(0.1)
    assert s3.objects == {}
    assert len(transcribe.deleted) == 1
