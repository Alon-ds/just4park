import asyncio
import logging

from fastapi import APIRouter, Depends, File, Form, UploadFile
from pydantic import BaseModel

from services.ai_service.voice.stt import (
    DEFAULT_LANGUAGE,
    SUPPORTED_LANGUAGES,
    VOICE_TIMEOUT,
    SpeechToText,
    get_speech_to_text,
    rate_limiter,
)
from services.shared.auth import get_current_user
from services.shared.config import settings
from services.shared.errors import AppError
from services.shared.models import User

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/v1/voice", tags=["voice"])

VOICE_INVALID_AUDIO = "VOICE_INVALID_AUDIO"
VOICE_AUDIO_TOO_LARGE = "VOICE_AUDIO_TOO_LARGE"
VOICE_UNSUPPORTED_MEDIA = "VOICE_UNSUPPORTED_MEDIA"
VOICE_RATE_LIMITED = "VOICE_RATE_LIMITED"

CONTENT_TYPE_FORMATS = {
    "audio/webm": "webm",
    "audio/ogg": "ogg",
    "audio/mp4": "mp4",
    "audio/x-m4a": "mp4",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/wave": "wav",
}
# Allowed slack over the limit for clients that round the recorded duration up.
DURATION_TOLERANCE_MS = 500


class TranscribeResponse(BaseModel):
    transcript: str
    language: str
    duration_ms: int | None = None


def _matches_container(audio: bytes, media_format: str) -> bool:
    if media_format == "webm":
        return audio.startswith(b"\x1a\x45\xdf\xa3")
    if media_format == "ogg":
        return audio.startswith(b"OggS")
    if media_format == "mp4":
        return audio[4:8] == b"ftyp"
    if media_format == "wav":
        return audio.startswith(b"RIFF") and audio[8:12] == b"WAVE"
    return False


@router.post("/transcribe", response_model=TranscribeResponse)
async def transcribe(
    audio: UploadFile = File(...),
    language: str = Form(DEFAULT_LANGUAGE),
    duration_ms: int | None = Form(default=None, ge=0),
    user: User = Depends(get_current_user),
    stt: SpeechToText = Depends(get_speech_to_text),
) -> TranscribeResponse:
    if not rate_limiter.allow(
        str(user.id),
        settings.VOICE_REQUESTS_PER_USER_PER_MINUTE,
        settings.VOICE_REQUESTS_PER_USER_PER_DAY,
    ):
        raise AppError(
            VOICE_RATE_LIMITED, "Too many voice requests", 429, headers={"Retry-After": "60"}
        )

    if language not in SUPPORTED_LANGUAGES:
        raise AppError(VOICE_INVALID_AUDIO, "Unsupported language", 400)
    base_type = (audio.content_type or "").split(";")[0].strip().lower()
    media_format = CONTENT_TYPE_FORMATS.get(base_type)
    if media_format is None:
        raise AppError(VOICE_UNSUPPORTED_MEDIA, "Unsupported audio type", 415)
    max_seconds_ms = int(settings.VOICE_MAX_AUDIO_SECONDS * 1000)
    if duration_ms is not None and duration_ms > max_seconds_ms + DURATION_TOLERANCE_MS:
        raise AppError(VOICE_AUDIO_TOO_LARGE, "Recording is too long", 413)

    data = await audio.read(settings.VOICE_MAX_AUDIO_BYTES + 1)
    if len(data) > settings.VOICE_MAX_AUDIO_BYTES:
        raise AppError(VOICE_AUDIO_TOO_LARGE, "Audio file is too large", 413)
    if not data or not _matches_container(data, media_format):
        raise AppError(VOICE_INVALID_AUDIO, "Audio file is not valid", 400)

    try:
        transcript = await asyncio.wait_for(
            stt.transcribe(data, media_format, language), settings.VOICE_TIMEOUT_SECONDS
        )
    except TimeoutError:
        raise AppError(VOICE_TIMEOUT, "Transcription timed out", 504) from None
    logger.info("voice transcription ok: %d bytes, %d chars", len(data), len(transcript))
    return TranscribeResponse(transcript=transcript, language=language, duration_ms=duration_ms)
