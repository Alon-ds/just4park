"""Streaming transcriber logic with fake client and decoder (no AWS, no S3, no network)."""

from collections.abc import AsyncIterator

import pytest

from services.ai_service.voice.provider import TranscriptionError
from services.ai_service.voice.transcribe import (
    PCM_SAMPLE_RATE,
    TranscribeTranscriber,
    TranscriptEvent,
)


class FakeDecoder:
    def __init__(self, pcm: bytes = b"\x01\x00" * 1600, fail: bool = False) -> None:
        self.pcm = pcm
        self.fail = fail
        self.seen: list[str] = []

    async def to_pcm16(self, audio: bytes, content_type: str) -> bytes:
        self.seen.append(content_type)
        if self.fail:
            raise ValueError("cannot decode")
        return self.pcm


class FakeClient:
    def __init__(self, events: list[TranscriptEvent], fail: bool = False) -> None:
        self.events = events
        self.fail = fail
        self.calls: list[tuple[int, str, int]] = []

    async def stream(
        self, pcm: bytes, language_code: str, sample_rate: int
    ) -> AsyncIterator[TranscriptEvent]:
        self.calls.append((len(pcm), language_code, sample_rate))
        if self.fail:
            raise RuntimeError("stream broke")
        for event in self.events:
            yield event


async def test_joins_final_segments_and_ignores_partials() -> None:
    client = FakeClient(
        [
            TranscriptEvent("תמצא", is_partial=True),
            TranscriptEvent("תמצא לי חניה", is_partial=False),
            TranscriptEvent("ליד", is_partial=True),
            TranscriptEvent("ליד הבימה", is_partial=False),
        ]
    )
    transcriber = TranscribeTranscriber(client, FakeDecoder())
    text = await transcriber.transcribe(b"audio", "audio/webm", "he-IL")
    assert text == "תמצא לי חניה ליד הבימה"


async def test_sends_pcm_at_the_agreed_rate_and_language() -> None:
    client = FakeClient([TranscriptEvent("hello", is_partial=False)])
    decoder = FakeDecoder()
    await TranscribeTranscriber(client, decoder).transcribe(b"x", "audio/ogg", "en-US")
    assert client.calls == [(len(decoder.pcm), "en-US", PCM_SAMPLE_RATE)]
    assert decoder.seen == ["audio/ogg"]


async def test_unsupported_language_is_rejected_before_any_work() -> None:
    client = FakeClient([])
    decoder = FakeDecoder()
    with pytest.raises(TranscriptionError):
        await TranscribeTranscriber(client, decoder).transcribe(b"x", "audio/webm", "fr-FR")
    assert client.calls == []
    assert decoder.seen == []


async def test_decode_failure_becomes_transcription_error() -> None:
    with pytest.raises(TranscriptionError):
        await TranscribeTranscriber(FakeClient([]), FakeDecoder(fail=True)).transcribe(
            b"x", "audio/webm", "he-IL"
        )


async def test_empty_decoded_audio_is_an_error() -> None:
    with pytest.raises(TranscriptionError):
        await TranscribeTranscriber(FakeClient([]), FakeDecoder(pcm=b"")).transcribe(
            b"x", "audio/webm", "he-IL"
        )


async def test_stream_failure_hides_provider_details() -> None:
    with pytest.raises(TranscriptionError) as info:
        await TranscribeTranscriber(FakeClient([], fail=True), FakeDecoder()).transcribe(
            b"x", "audio/webm", "he-IL"
        )
    assert "stream broke" not in str(info.value)


async def test_stream_failure_logs_only_stage_and_error_class(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level("WARNING"), pytest.raises(TranscriptionError):
        await TranscribeTranscriber(FakeClient([], fail=True), FakeDecoder()).transcribe(
            b"x", "audio/webm", "he-IL"
        )
    record = next(
        r for r in caplog.records if r.getMessage() == "voice streaming transcription failed"
    )
    assert record.stage == "stream"  # type: ignore[attr-defined]
    assert record.error_type == "RuntimeError"  # type: ignore[attr-defined]
    assert "stream broke" not in caplog.text


async def test_no_final_text_returns_empty_string() -> None:
    client = FakeClient([TranscriptEvent("noise", is_partial=True)])
    text = await TranscribeTranscriber(client, FakeDecoder()).transcribe(
        b"x", "audio/webm", "he-IL"
    )
    assert text == ""
