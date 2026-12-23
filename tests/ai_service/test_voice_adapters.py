"""ffmpeg decoder and Amazon client adapters with fakes (no ffmpeg, no AWS)."""

from types import SimpleNamespace

import pytest

from services.ai_service.routes.voice import get_transcriber
from services.ai_service.voice.amazon_client import AmazonTranscribeClient
from services.ai_service.voice.ffmpeg_decoder import (
    FFMPEG_ARGS,
    MAX_PCM_BYTES,
    DecodeError,
    FfmpegDecoder,
)
from services.ai_service.voice.provider import UnconfiguredTranscriber
from services.ai_service.voice.transcribe import TranscribeTranscriber
from services.shared.config import settings


async def test_decoder_pipes_audio_and_returns_pcm() -> None:
    seen: dict[str, object] = {}

    async def runner(args: list[str], data: bytes, timeout: float) -> bytes:
        seen.update(args=args, data=data, timeout=timeout)
        return b"\x00\x01" * 10

    pcm = await FfmpegDecoder(runner, timeout=3).to_pcm16(b"webm-bytes", "audio/webm")
    assert pcm == b"\x00\x01" * 10
    assert seen["args"] == FFMPEG_ARGS and seen["data"] == b"webm-bytes" and seen["timeout"] == 3
    assert "pipe:0" in FFMPEG_ARGS and "pipe:1" in FFMPEG_ARGS  # no temp files


async def test_decoder_rejects_overlong_output() -> None:
    async def runner(args: list[str], data: bytes, timeout: float) -> bytes:
        return b"\x00" * (MAX_PCM_BYTES + 2)

    with pytest.raises(DecodeError):
        await FfmpegDecoder(runner).to_pcm16(b"x", "audio/webm")


class _Input:
    def __init__(self) -> None:
        self.chunks: list[bytes] = []
        self.ended = False

    async def send_audio_event(self, audio_chunk: bytes) -> None:
        self.chunks.append(audio_chunk)

    async def end_stream(self) -> None:
        self.ended = True


async def test_amazon_client_streams_pcm_and_maps_events() -> None:
    inp = _Input()

    async def output():
        yield SimpleNamespace(
            transcript=SimpleNamespace(
                results=[
                    SimpleNamespace(
                        is_partial=True, alternatives=[SimpleNamespace(transcript="חני")]
                    ),
                    SimpleNamespace(
                        is_partial=False, alternatives=[SimpleNamespace(transcript="חניה")]
                    ),
                    SimpleNamespace(is_partial=False, alternatives=[]),
                ]
            )
        )

    class Fake:
        def __init__(self, region: str) -> None:
            self.region = region

        async def start_stream_transcription(self, **kwargs: object) -> object:
            assert kwargs == {
                "language_code": "he-IL",
                "media_sample_rate_hz": 16000,
                "media_encoding": "pcm",
            }
            return SimpleNamespace(input_stream=inp, output_stream=output())

    client = AmazonTranscribeClient("us-east-1", client_factory=Fake)
    events = [e async for e in client.stream(b"\x01" * 20000, "he-IL", 16000)]
    assert [(e.text, e.is_partial) for e in events] == [("חני", True), ("חניה", False)]
    assert b"".join(inp.chunks) == b"\x01" * 20000 and inp.ended


def test_factory_returns_real_provider_only_when_selected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "VOICE_PROVIDER", "disabled")
    assert isinstance(get_transcriber(), UnconfiguredTranscriber)
    monkeypatch.setattr(settings, "VOICE_PROVIDER", "transcribe")
    assert isinstance(get_transcriber(), TranscribeTranscriber)
