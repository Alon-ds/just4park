"""Speech-to-text provider interface. Real providers plug in here without touching the route."""

from typing import Protocol


class TranscriptionError(Exception):
    """The provider failed; the message is internal and never shown to users."""


class Transcriber(Protocol):
    """The interface of a speech-to-text provider."""

    async def transcribe(self, audio: bytes, content_type: str, language: str) -> str:
        """Convert a recording to text in the given language."""
        ...


class UnconfiguredTranscriber:
    """Used when no provider is approved/configured."""

    async def transcribe(self, audio: bytes, content_type: str, language: str) -> str:
        """Always fails with "no voice provider configured"."""
        raise TranscriptionError("no voice provider configured")
