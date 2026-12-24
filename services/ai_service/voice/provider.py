"""Speech-to-text provider interface. Real providers plug in here without touching the route."""

from typing import Protocol


class TranscriptionError(Exception):
    """The provider failed; the message is internal and never shown to users."""


class Transcriber(Protocol):
    async def transcribe(self, audio: bytes, content_type: str, language: str) -> str: ...


class UnconfiguredTranscriber:
    """Used when no provider is approved/configured."""

    async def transcribe(self, audio: bytes, content_type: str, language: str) -> str:
        raise TranscriptionError("no voice provider configured")
