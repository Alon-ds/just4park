import asyncio
import logging
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, UploadFile
from pydantic import BaseModel, Field

from services.ai_service.voice.amazon_client import AmazonTranscribeClient
from services.ai_service.voice.bedrock_model import BedrockLanguageModel, make_bedrock_client
from services.ai_service.voice.ffmpeg_decoder import FfmpegDecoder
from services.ai_service.voice.interpret import (
    InterpretContext,
    LanguageModel,
    VoiceInterpretation,
    interpret_transcript,
)
from services.ai_service.voice.places_client import (
    AmazonPlaceSearcher,
    PlaceSearcher,
    PlaceSearchError,
)
from services.ai_service.voice.provider import (
    Transcriber,
    TranscriptionError,
    UnconfiguredTranscriber,
)
from services.ai_service.voice.resolution_cache import ResolutionCache, cache_key
from services.ai_service.voice.resolve import Resolution, ResolveConfig, resolve_destination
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
    """The result of speech to text: a request id, the text and the language."""

    request_id: str
    transcript: str
    language: str


def get_transcriber() -> Transcriber:
    """The speech-to-text service to use: Amazon Transcribe (with audio conversion) when
    configured, otherwise one that reports the service as not configured.
    """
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
    """Convert an uploaded audio recording to text. Returns 503 when voice transcription is turned
    off.
    """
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


class InterpretRequest(BaseModel):
    """Request body to interpret a transcript: the text, whether results are on screen (for follow-
    ups like "the first one"), how many, and the language.
    """

    transcript: str = Field(min_length=1, max_length=500)
    has_results: bool = False
    result_count: int = Field(default=0, ge=0, le=100)
    language: Literal["he", "en"] = "he"


class InterpretResponse(VoiceInterpretation):
    """The interpreted request (intent, destination, time, price and filters) with a request id."""

    request_id: str


def get_language_model() -> LanguageModel:
    """The small language model (Bedrock) used to turn a sentence into a structured request."""
    return BedrockLanguageModel(make_bedrock_client(), settings.VOICE_INTERPRET_MODEL)


@router.post("/interpret", response_model=InterpretResponse)
async def interpret(
    body: InterpretRequest,
    _user: User = Depends(get_current_user),
    model: LanguageModel = Depends(get_language_model),
) -> InterpretResponse:
    """Understand a transcript with the language model and return a structured search request.
    Returns 503 when turned off.
    """
    request_id = f"voice-{uuid.uuid4()}"
    if not settings.VOICE_INTERPRET_ENABLED:
        raise AppError(
            VOICE_UNAVAILABLE, VOICE_UNAVAILABLE_MESSAGE, 503, {"request_id": request_id}
        )
    context = InterpretContext(
        has_results=body.has_results, result_count=body.result_count, language=body.language
    )
    try:
        result = await asyncio.wait_for(
            interpret_transcript(body.transcript, context, model), settings.VOICE_TIMEOUT_SECONDS
        )
    except TimeoutError:
        result = VoiceInterpretation(intent="unsupported", reason="model_unavailable")
    return InterpretResponse(**result.model_dump(), request_id=request_id)


class NearPoint(BaseModel):
    """The driver's position, used only to choose between places of the same name."""

    lat: float = Field(ge=-90, le=90, allow_inf_nan=False)
    lon: float = Field(ge=-180, le=180, allow_inf_nan=False)


class ResolveRequest(BaseModel):
    """Request body to find a destination: the spoken place name and optionally the driver's
    position (used for this answer only, never stored or logged).
    """

    text: str = Field(min_length=1, max_length=200)
    # The driver's position, when known. Used for this answer only: never stored or logged.
    near: NearPoint | None = None


class ResolveResponse(Resolution):
    """The result of the place lookup, with a request id."""

    request_id: str


_resolution_cache = ResolutionCache(
    settings.VOICE_RESOLVE_CACHE_TTL_S, settings.VOICE_RESOLVE_CACHE_MAX
)


def get_place_searcher() -> PlaceSearcher:
    """The place-search service (Amazon Location) used to find places."""
    return AmazonPlaceSearcher(settings.AWS_REGION)


@router.post("/resolve-destination", response_model=ResolveResponse)
async def resolve_destination_route(
    body: ResolveRequest,
    _user: User = Depends(get_current_user),
    searcher: PlaceSearcher = Depends(get_place_searcher),
) -> ResolveResponse:
    """Turn a spoken place name into a real place: a known landmark, a geocoded address or an
    ambiguous list. Returns 503 when turned off.
    """
    request_id = f"voice-{uuid.uuid4()}"
    if not settings.VOICE_RESOLVE_ENABLED:
        raise AppError(
            VOICE_UNAVAILABLE, VOICE_UNAVAILABLE_MESSAGE, 503, {"request_id": request_id}
        )
    key = cache_key(body.text)
    cached = _resolution_cache.get(key)
    # Candidates mean that the position could have chosen another place.
    if cached is not None and (body.near is None or not cached.candidates):
        return ResolveResponse(**cached.model_copy(deep=True).model_dump(), request_id=request_id)
    config = ResolveConfig(
        snap_radius_m=settings.VOICE_SNAP_RADIUS_M,
        center_lat=settings.VOICE_SERVICE_CENTER_LAT,
        center_lon=settings.VOICE_SERVICE_CENTER_LON,
        service_radius_m=settings.VOICE_SERVICE_RADIUS_M,
    )
    near = (body.near.lat, body.near.lon) if body.near else None
    try:
        result = await asyncio.wait_for(
            resolve_destination(body.text, searcher, config, near), settings.VOICE_TIMEOUT_SECONDS
        )
    except (TimeoutError, PlaceSearchError):
        # Never log the destination text or the provider's error text.
        logger.warning("voice destination resolution failed request_id=%s", request_id)
        raise AppError(
            VOICE_UNAVAILABLE, VOICE_UNAVAILABLE_MESSAGE, 503, {"request_id": request_id}
        ) from None
    if near is None or not result.candidates:
        _resolution_cache.put(key, result.model_copy(deep=True))
    return ResolveResponse(**result.model_dump(), request_id=request_id)
