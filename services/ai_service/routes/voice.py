import asyncio
import logging
import uuid

from fastapi import APIRouter, Depends, File, Form, UploadFile
from pydantic import BaseModel

from services.ai_service.voice.amazon_client import AmazonTranscribeClient
from services.ai_service.voice.ffmpeg_decoder import FfmpegDecoder
from services.ai_service.voice.provider import (
    Transcriber,
    TranscriptionError,
    UnconfiguredTranscriber,
)
from services.ai_service.voice.transcribe import TranscribeTranscriber
from services.shared.auth import get_current_user
from services.shared.config import settings
from services.shared.errors import AppError
from services.shared.models import User

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/v1/voice", tags=["voice"])

VOICE_UNAVAILABLE = "VOICE_TRANSCRIPTION_UNAVAILABLE"
VOICE_UNAVAILABLE_MESSAGE = "שירות הקול אינו זמין כרגע"
VOICE_BAD_AUDIO = "VOICE_INVALID_AUDIO"
SUPPORTED_LANGUAGES = {"he-IL", "en-US"}
ALLOWED_MIME = {"audio/webm", "audio/ogg", "audio/mp4", "audio/mpeg", "audio/wav", "audio/x-wav"}


class TranscriptionResponse(BaseModel):
    request_id: str
    transcript: str
    language: str


def get_transcriber() -> Transcriber:
    if settings.VOICE_PROVIDER == "transcribe":
        return TranscribeTranscriber(AmazonTranscribeClient(settings.AWS_REGION), FfmpegDecoder())
    return UnconfiguredTranscriber()


@router.post("/transcriptions", response_model=TranscriptionResponse)
async def create_transcription(
    audio: UploadFile = File(...),
    language: str = Form("he-IL"),
    _user: User = Depends(get_current_user),
    transcriber: Transcriber = Depends(get_transcriber),
) -> TranscriptionResponse:
    request_id = f"voice-{uuid.uuid4()}"
    if not settings.VOICE_TRANSCRIPTION_ENABLED:
        raise AppError(
            VOICE_UNAVAILABLE, VOICE_UNAVAILABLE_MESSAGE, 503, {"request_id": request_id}
        )
    if language not in SUPPORTED_LANGUAGES:
        raise AppError(VOICE_BAD_AUDIO, "שפה לא נתמכת", 400, {"request_id": request_id})
    mime = (audio.content_type or "").split(";")[0].strip().lower()
    if mime not in ALLOWED_MIME:
        raise AppError(VOICE_BAD_AUDIO, "סוג ההקלטה אינו נתמך", 415, {"request_id": request_id})

    # Read at most limit+1 bytes so an oversized upload is rejected without buffering it all.
    limit = settings.VOICE_MAX_AUDIO_BYTES
    data = await audio.read(limit + 1)
    if len(data) > limit:
        raise AppError(VOICE_BAD_AUDIO, "ההקלטה ארוכה מדי", 413, {"request_id": request_id})
    if not data:
        raise AppError(VOICE_BAD_AUDIO, "ההקלטה ריקה", 400, {"request_id": request_id})

    try:
        transcript = await asyncio.wait_for(
            transcriber.transcribe(data, mime, language), settings.VOICE_TIMEOUT_SECONDS
        )
    except (TimeoutError, TranscriptionError):
        # Never log audio or transcript content.
        logger.warning("voice transcription failed request_id=%s", request_id)
        raise AppError(
            VOICE_UNAVAILABLE, VOICE_UNAVAILABLE_MESSAGE, 503, {"request_id": request_id}
        ) from None
    transcript = transcript.strip()
    if not transcript:
        raise AppError(VOICE_BAD_AUDIO, "לא זוהה דיבור", 422, {"request_id": request_id})
    return TranscriptionResponse(request_id=request_id, transcript=transcript, language=language)
