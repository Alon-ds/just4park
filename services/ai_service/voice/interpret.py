"""Turn a voice transcript into a validated, closed-schema search instruction.

The language model only proposes parameters; it never executes anything. Requests to book, pay,
cancel or appeal are refused before the model is called, and the model's output is validated
against a closed schema, so nothing outside plain parking search can be produced.
"""

import json
import logging
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from services.ai_service.voice.cities import with_left_out_city

logger = logging.getLogger(__name__)

MAX_DESTINATION_LEN = 120

Intent = Literal[
    "search_parking", "refine_search", "select_result", "read_results", "navigate", "unsupported"
]
Reason = Literal["blocked_action", "invalid_model_output", "model_unavailable", "empty_transcript"]

# Stems only; Hebrew one-letter prefixes (ו, ל, ה, ב, ש, כ, מ) are stripped before matching.
_BLOCKED_STEMS = frozenset(
    {
        "הזמן",
        "הזמנה",
        "הזמנות",
        "תזמין",
        "תזמיני",
        "אזמין",
        "להזמין",
        "בטל",
        "תבטל",
        "תבטלי",
        "ביטול",
        "לבטל",
        "שלם",
        "תשלם",
        "תשלמי",
        "תשלום",
        "לשלם",
        "ערעור",
        "ערער",
        "לערער",
        "ערעורים",
        "החזר",
        "זיכוי",
        "מחק",
        "תמחק",
        "הזמנתי",
        "הזמנת",
        "הזמינו",
        "הזמיני",
        "יזמין",
        "נזמין",
        "זמנתי",
        "בטלי",
        "בטלתי",
        "יבטל",
        "נבטל",
        "אבטל",
        "ביטלתי",
        "בוטל",
        "שלמי",
        "שילם",
        "שילמתי",
        "שילמת",
        "נשלם",
        "אשלם",
        "ישלם",
        "ערערי",
        "ערערתי",
        "תערער",
        "תערערי",
        "אערער",
        "נערער",
        "יערער",
        "מחקי",
        "מחקתי",
        "תמחקי",
        "אמחק",
        "נמחק",
        "ימחק",
        "מחיקה",
        "מחוק",
        "החזרים",
        "החזרתי",
        "זיכויים",
        "ערעורי",
        "להחזיר",
        "תחזיר",
        "תחזירי",
        "נחזיר",
        "אחזיר",
        "יחזיר",
        "אחייב",
        "תחייב",
        "תחייבי",
        "נחייב",
        "יחייב",
        "לחייב",
        "חיוב",
        "חיובים",
        "ביטולים",
        "תשלומים",
        "בוק",
        "book",
        "booking",
        "reserve",
        "reservation",
        "pay",
        "payment",
        "cancel",
        "refund",
        "appeal",
        "delete",
        "purchase",
        "buy",
        "checkout",
        "charge",
    }
)
_HEBREW_PREFIXES = "ולהבשכמ"
# Future-tense prefixes (you/he/we/I). Stripped only when the rest is itself a blocked stem,
# so ordinary words such as תחנה, תל, תמצא, תחפש stay allowed.
_FUTURE_PREFIXES = "תינא"


def normalize(text: str) -> str:
    """Normalize text for matching: unify the Unicode form, drop niqqud and quote marks and
    punctuation, collapse spaces and lower-case it.
    """
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"[\u0591-\u05c7]", "", text)
    text = re.sub(r"[\u05f3\u05f4'’\"“”]", "", text)
    text = re.sub(r"[^\w\s]", " ", text, flags=re.UNICODE)
    return re.sub(r"\s+", " ", text).strip().lower()


def _is_blocked_stem_with_prefix(token: str) -> bool:
    """True when a word is a blocked action word (book, pay, cancel, appeal), alone or after one
    Hebrew prefix letter.
    """
    if token in _BLOCKED_STEMS:
        return True
    return len(token) > 3 and token[0] in _HEBREW_PREFIXES and token[1:] in _BLOCKED_STEMS


_FINAL_FORMS = {"מ": "ם", "נ": "ן", "כ": "ך", "צ": "ץ", "פ": "ף"}


def _is_blocked_form(token: str) -> bool:
    """True when a word is a blocked action word, also with a future-tense prefix letter."""
    if _is_blocked_stem_with_prefix(token):
        return True
    return (
        len(token) > 3 and token[0] in _FUTURE_PREFIXES and _is_blocked_stem_with_prefix(token[1:])
    )


def contains_blocked_action(transcript: str) -> bool:
    """True when the transcript asks for booking, payment, cancellation or an appeal, including
    Hebrew prefixes and plural forms. Such requests are refused before the model is called.
    """
    for token in normalize(transcript).split():
        if _is_blocked_form(token):
            return True
        # Plural suffixes (בטלו, תבטלו, ביטולים): strip only when the rest is a blocked form.
        if (
            len(token) > 3
            and token[-1] == "ו"
            and _is_blocked_form(token[:-1][:-1] + _FINAL_FORMS.get(token[-2], token[-2]))
        ):
            return True
        if len(token) > 4 and token[-2:] in ("ים", "ות") and _is_blocked_form(token[:-2]):
            return True
    return False


class VoiceInterpretation(BaseModel):
    """The checked result of understanding a request: the intent, the confidence, the destination
    text, time, duration, maximum price, filters, a follow-up and whether the user must confirm.
    Unknown fields are not allowed.
    """

    model_config = ConfigDict(extra="forbid")

    intent: Intent
    confidence: Literal["high", "medium", "low"] = "high"
    destination_text: str | None = Field(default=None, max_length=MAX_DESTINATION_LEN)
    start_at: datetime | None = None
    duration_minutes: int | None = Field(default=None, ge=5, le=1440)
    max_price_per_hour: float | None = Field(default=None, ge=0, le=1000)
    filters: list[Literal["covered", "private", "ev", "accessible"]] = Field(
        default_factory=list, max_length=4
    )
    follow_up: Literal["cheaper", "closer", "next", "previous", "select_first", "repeat"] | None = (
        None
    )
    needs_confirmation: bool = False
    reason: Reason | None = None

    @model_validator(mode="after")
    def _decide_confirmation(self) -> "VoiceInterpretation":
        """Require confirmation for a search without a destination or with less than high
        confidence, and for any low-confidence result.
        """
        if self.intent == "search_parking" and (
            not self.destination_text or self.confidence != "high"
        ):
            self.needs_confirmation = True
        elif self.confidence == "low":
            self.needs_confirmation = True
        return self


@dataclass(frozen=True)
class InterpretContext:
    """What the screen currently shows, so follow-ups like "the next one" make sense."""

    has_results: bool = False
    result_count: int = 0
    language: Literal["he", "en"] = "he"


class LanguageModel(Protocol):
    """The interface of the language model that interprets a transcript."""

    async def complete(self, transcript: str, context: InterpretContext) -> str:
        """Ask the model to interpret the transcript and return its raw text answer."""
        ...


def _unsupported(reason: Reason) -> VoiceInterpretation:
    """An "unsupported" interpretation with the reason."""
    return VoiceInterpretation(intent="unsupported", reason=reason)


def _extract_json(raw: str) -> object:
    """Parse the model's answer as JSON, removing a code fence around it if there is one."""
    text = raw.strip()
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, flags=re.DOTALL)
    if fenced:
        text = fenced.group(1)
    return json.loads(text)


def _keep_city(transcript: str, heard: VoiceInterpretation) -> VoiceInterpretation:
    """Put back a city that the model left out, so that the resolver can check it."""
    text = (heard.destination_text or "").strip()
    if not text:
        return heard
    city = with_left_out_city(transcript, text)[len(text) :]
    if not city:
        return heard
    text = text[: MAX_DESTINATION_LEN - len(city)] + city
    return heard.model_copy(update={"destination_text": text[:MAX_DESTINATION_LEN]})


async def interpret_transcript(
    transcript: str, context: InterpretContext, model: LanguageModel
) -> VoiceInterpretation:
    """Turn a transcript into a checked search request. An empty transcript or a blocked action is
    refused before the model is called; the model's answer is then parsed and validated, and any
    model or format error gives an "unsupported" result. The transcript and the answer are never
    logged.
    """
    if not transcript.strip():
        return _unsupported("empty_transcript")
    if contains_blocked_action(transcript):
        return _unsupported("blocked_action")
    try:
        raw = await model.complete(transcript, context)
    except Exception as exc:
        # Never log the transcript or the model reply; the exception class name only.
        logger.warning(
            "voice interpretation model call failed",
            extra={"stage": "model", "error_type": type(exc).__name__},
        )
        return _unsupported("model_unavailable")
    try:
        payload = _extract_json(raw)
        if not isinstance(payload, dict):
            raise ValueError("not an object")
        payload.pop("reason", None)
        payload.pop("needs_confirmation", None)
        return _keep_city(transcript, VoiceInterpretation.model_validate(payload))
    except (ValueError, ValidationError):
        return _unsupported("invalid_model_output")
