"""Amazon Transcribe streaming provider, written against small protocols.

Streaming is used (not batch) because batch jobs need the audio stored in S3, which would break the
"audio is held in memory only" rule. Streaming accepts only FLAC, Ogg Opus or signed 16-bit
little-endian PCM, so browser recordings (WebM/MP4) are converted first by an injected decoder.
No AWS SDK is imported here; the real client and decoder are wired separately after owner approval.
"""

import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Protocol

from services.ai_service.voice.provider import TranscriptionError

logger = logging.getLogger(__name__)

PCM_SAMPLE_RATE = 16000
SUPPORTED_LANGUAGES = frozenset({"he-IL", "en-US"})


@dataclass(frozen=True)
class TranscriptEvent:
    """A piece of transcript from the streaming service, and whether it is partial."""

    text: str
    is_partial: bool


class AudioDecoder(Protocol):
    """The interface of a decoder that turns a recording into PCM audio."""

    async def to_pcm16(self, audio: bytes, content_type: str) -> bytes:
        """Return mono signed 16-bit little-endian PCM at PCM_SAMPLE_RATE."""
        ...


class StreamingClient(Protocol):
    """The interface of a streaming speech-to-text client."""

    def stream(
        self, pcm: bytes, language_code: str, sample_rate: int
    ) -> AsyncIterator[TranscriptEvent]:
        """Stream the audio to the service and yield the transcript events as they arrive."""
        ...


class TranscribeTranscriber:
    """Speech to text: decodes the recording to PCM, streams it to the service and joins the final
    text.
    """

    def __init__(self, client: StreamingClient, decoder: AudioDecoder) -> None:
        """Create it with a streaming client and an audio decoder."""
        self._client = client
        self._decoder = decoder

    async def transcribe(self, audio: bytes, content_type: str, language: str) -> str:
        """Convert a recording to text in the given language. Raises TranscriptionError for an
        unsupported language, audio that cannot be decoded or is empty, and a failed service.
        """
        if language not in SUPPORTED_LANGUAGES:
            raise TranscriptionError("unsupported language")
        try:
            pcm = await self._decoder.to_pcm16(audio, content_type)
        except Exception as exc:
            logger.warning(
                "voice decode failed", extra={"stage": "decode", "error_type": type(exc).__name__}
            )
            raise TranscriptionError("audio could not be decoded") from None
        if not pcm:
            raise TranscriptionError("decoded audio is empty")
        segments: list[str] = []
        try:
            async for event in self._client.stream(pcm, language, PCM_SAMPLE_RATE):
                if not event.is_partial and event.text.strip():
                    segments.append(event.text.strip())
        except Exception as exc:
            # Only the exception class is logged: never audio, transcript or provider messages,
            # which can carry account ids or ARNs. The class is enough to tell, for example, a
            # credentials failure from a throttle or a network error.
            logger.warning(
                "voice streaming transcription failed",
                extra={"stage": "stream", "error_type": type(exc).__name__},
            )
            raise TranscriptionError("streaming transcription failed") from None
        return " ".join(segments)
