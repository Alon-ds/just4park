"""Real Amazon Transcribe streaming client.

The `amazon-transcribe` package (optional extra `voice`) is imported lazily so the service and its
tests run without it. Not yet exercised against AWS: verify with a real call after owner approval.
"""

import asyncio
from collections.abc import AsyncIterator
from typing import Any

from services.ai_service.voice.transcribe import TranscriptEvent

CHUNK_BYTES = 8000  # 250 ms of 16 kHz 16-bit mono


class AmazonTranscribeClient:
    def __init__(self, region: str, client_factory: Any = None) -> None:
        self._region = region
        self._client_factory = client_factory

    def _make_client(self) -> Any:
        if self._client_factory is not None:
            return self._client_factory(region=self._region)
        from amazon_transcribe.client import (
            TranscribeStreamingClient,  # type: ignore[import-not-found]
        )

        return TranscribeStreamingClient(region=self._region)

    async def stream(
        self, pcm: bytes, language_code: str, sample_rate: int
    ) -> AsyncIterator[TranscriptEvent]:
        client = self._make_client()
        stream = await client.start_stream_transcription(
            language_code=language_code,
            media_sample_rate_hz=sample_rate,
            media_encoding="pcm",
        )

        async def send() -> None:
            for start in range(0, len(pcm), CHUNK_BYTES):
                await stream.input_stream.send_audio_event(
                    audio_chunk=pcm[start : start + CHUNK_BYTES]
                )
            await stream.input_stream.end_stream()

        sender = asyncio.create_task(send())
        try:
            async for event in stream.output_stream:
                for result in event.transcript.results:
                    if result.alternatives:
                        yield TranscriptEvent(
                            text=result.alternatives[0].transcript,
                            is_partial=bool(result.is_partial),
                        )
            await sender
        finally:
            if not sender.done():
                sender.cancel()
