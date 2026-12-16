import asyncio
import logging
import time
import uuid
from typing import Any, Protocol

import boto3
import httpx

from services.shared.config import settings
from services.shared.errors import AppError

logger = logging.getLogger(__name__)

VOICE_UNAVAILABLE = "VOICE_UNAVAILABLE"
VOICE_NO_SPEECH = "VOICE_NO_SPEECH"
VOICE_TIMEOUT = "VOICE_TIMEOUT"

SUPPORTED_LANGUAGES = {"he-IL", "en-US"}
DEFAULT_LANGUAGE = "he-IL"
POLL_INTERVAL_SECONDS = 0.5

# Container name used by the transcription provider for each accepted upload type.
MEDIA_FORMATS = {"webm": "webm", "ogg": "ogg", "mp4": "mp4", "wav": "wav"}


class SpeechToText(Protocol):
    async def transcribe(self, audio: bytes, media_format: str, language: str) -> str:
        """Return the transcript, or raise AppError (VOICE_NO_SPEECH, VOICE_UNAVAILABLE)."""
        ...


class DisabledSpeechToText:
    async def transcribe(self, audio: bytes, media_format: str, language: str) -> str:
        raise AppError(VOICE_UNAVAILABLE, "Voice search is not available", 503)


class AwsTranscribeSpeechToText:
    """Batch Amazon Transcribe job on a temporary S3 object that is always removed afterwards."""

    def __init__(
        self,
        bucket: str,
        prefix: str,
        region: str,
        *,
        transcribe_client: Any = None,
        s3_client: Any = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._bucket = bucket
        self._prefix = prefix
        self._transcribe = transcribe_client or boto3.client("transcribe", region_name=region)
        self._s3 = s3_client or boto3.client("s3", region_name=region)
        self._http = http_client

    async def transcribe(self, audio: bytes, media_format: str, language: str) -> str:
        job_name = f"j4p-voice-{uuid.uuid4().hex}"
        key = f"{self._prefix}{job_name}.{media_format}"
        uploaded = False
        job_started = False
        try:
            await asyncio.to_thread(
                self._s3.put_object,
                Bucket=self._bucket,
                Key=key,
                Body=audio,
                ServerSideEncryption="AES256",
            )
            uploaded = True
            job_started = True
            await asyncio.to_thread(
                self._transcribe.start_transcription_job,
                TranscriptionJobName=job_name,
                LanguageCode=language,
                MediaFormat=MEDIA_FORMATS[media_format],
                Media={"MediaFileUri": f"s3://{self._bucket}/{key}"},
            )
            transcript_uri = await self._wait_for_transcript_uri(job_name)
            text = await self._fetch_transcript(transcript_uri)
        except AppError:
            raise
        except Exception:
            logger.exception("voice transcription failed")
            raise AppError(VOICE_UNAVAILABLE, "Voice search is not available", 503) from None
        finally:
            await asyncio.shield(self._cleanup(job_name, key, uploaded, job_started))
        if not text.strip():
            raise AppError(VOICE_NO_SPEECH, "No speech was detected", 422)
        return text.strip()

    async def _wait_for_transcript_uri(self, job_name: str) -> str:
        while True:
            response = await asyncio.to_thread(
                self._transcribe.get_transcription_job, TranscriptionJobName=job_name
            )
            job = response["TranscriptionJob"]
            status = job["TranscriptionJobStatus"]
            if status == "COMPLETED":
                return str(job["Transcript"]["TranscriptFileUri"])
            if status == "FAILED":
                raise AppError(VOICE_UNAVAILABLE, "Voice search is not available", 503)
            await asyncio.sleep(POLL_INTERVAL_SECONDS)

    async def _fetch_transcript(self, uri: str) -> str:
        if self._http is not None:
            response = await self._http.get(uri, timeout=10)
        else:
            async with httpx.AsyncClient() as client:
                response = await client.get(uri, timeout=10)
        response.raise_for_status()
        transcripts = response.json()["results"]["transcripts"]
        return str(transcripts[0]["transcript"]) if transcripts else ""

    async def _cleanup(self, job_name: str, key: str, uploaded: bool, job_started: bool) -> None:
        if uploaded:
            try:
                await asyncio.to_thread(self._s3.delete_object, Bucket=self._bucket, Key=key)
            except Exception:
                logger.exception("voice audio cleanup failed for %s", key)
        if job_started:
            try:
                await asyncio.to_thread(
                    self._transcribe.delete_transcription_job, TranscriptionJobName=job_name
                )
            except Exception:
                logger.debug("voice job cleanup skipped for %s", job_name)


def get_speech_to_text() -> SpeechToText:
    if not settings.VOICE_ENABLED or settings.VOICE_STT_PROVIDER != "aws_transcribe":
        return DisabledSpeechToText()
    bucket = settings.VOICE_S3_BUCKET or settings.S3_DATA_BUCKET
    if not bucket:
        return DisabledSpeechToText()
    return AwsTranscribeSpeechToText(bucket, settings.VOICE_S3_PREFIX, settings.AWS_REGION)


class UserRateLimiter:
    """Per-process sliding windows, one minute and one day, keyed by user."""

    def __init__(self) -> None:
        self._hits: dict[str, list[float]] = {}

    def allow(self, user_id: str, per_minute: int, per_day: int, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        hits = [t for t in self._hits.get(user_id, []) if t > now - 86_400]
        recent = sum(1 for t in hits if t > now - 60)
        if recent >= per_minute or len(hits) >= per_day:
            self._hits[user_id] = hits
            return False
        hits.append(now)
        self._hits[user_id] = hits
        return True

    def reset(self) -> None:
        self._hits.clear()


rate_limiter = UserRateLimiter()
