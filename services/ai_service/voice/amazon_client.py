"""Real Amazon Transcribe streaming client.

The `amazon-transcribe` package (optional extra `voice`) is imported lazily so the service and its
tests run without it. Exercised once against AWS (he-IL, us-east-1) with the boto3 credential resolver below.
"""

import asyncio
from collections.abc import AsyncIterator
from typing import Any

from services.ai_service.voice.transcribe import TranscriptEvent

CHUNK_BYTES = 8000  # 250 ms of 16 kHz 16-bit mono


class BotoCredentialResolver:
    """Feeds the Transcribe SDK from boto3's credential chain.

    The SDK's own resolver (awscrt) cannot read `aws login` or SSO sessions and falls back to IMDS,
    which fails off EC2. boto3 resolves all of them, and refreshes expiring credentials, so the
    SDK now works wherever boto3 does. Duck-typed: the SDK only awaits `get_credentials()`.
    """

    def __init__(self, session: Any = None) -> None:
        """Keep an optional boto3 session (the default session is used otherwise)."""
        self._session = session

    def _frozen(self) -> Any:
        """The current AWS credentials as a fixed snapshot, or None."""
        import boto3

        session = self._session or boto3.Session()
        credentials = session.get_credentials()
        return credentials.get_frozen_credentials() if credentials is not None else None

    async def get_credentials(self) -> Any:
        """The credentials in the format the Transcribe client expects, read in a thread; None when
        there are none.
        """
        from amazon_transcribe.auth import Credentials  # type: ignore[import-not-found]

        frozen = await asyncio.to_thread(self._frozen)
        if frozen is None:
            return None
        return Credentials(
            access_key_id=frozen.access_key,
            secret_access_key=frozen.secret_key,
            session_token=frozen.token,
        )


class AmazonTranscribeClient:
    """Streaming speech-to-text with Amazon Transcribe."""

    def __init__(self, region: str, client_factory: Any = None) -> None:
        """Create the client for a region, with an optional client factory (for tests)."""
        self._region = region
        self._client_factory = client_factory

    def _make_client(self) -> Any:
        """Create the Transcribe streaming client with the boto3 credentials."""
        if self._client_factory is not None:
            return self._client_factory(region=self._region)
        from amazon_transcribe.client import (
            TranscribeStreamingClient,  # type: ignore[import-not-found]
        )

        return TranscribeStreamingClient(
            region=self._region,
            credential_resolver=BotoCredentialResolver(),  # type: ignore[arg-type]
        )

    async def stream(
        self, pcm: bytes, language_code: str, sample_rate: int
    ) -> AsyncIterator[TranscriptEvent]:
        """Send the audio to Transcribe in chunks and yield the transcript events (partial and
        final) as they arrive.
        """
        client = self._make_client()
        stream = await client.start_stream_transcription(
            language_code=language_code,
            media_sample_rate_hz=sample_rate,
            media_encoding="pcm",
        )

        async def send() -> None:
            """Send the audio chunks and end the stream."""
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
