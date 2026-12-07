"""APP-207: Fine classification engine.

Classifies parking fines by type using violation code, reason text and amount.
Preserves original extracted values alongside the classification result."""

import enum
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any


class FineType(enum.StrEnum):
    PARKING = "parking"
    SCOOTER = "scooter"
    ELECTRIC_BICYCLE = "electric_bicycle"
    BUS_LANE = "bus_lane"
    MUNICIPAL_ENFORCEMENT = "municipal_enforcement"
    FIXED_ADMINISTRATIVE_FINE = "fixed_administrative_fine"
    UNSUPPORTED = "unsupported"
    UNKNOWN = "unknown"


class LegalNoticeType(enum.StrEnum):
    PARKING_REPORT = "parking_report"  # דוח חניה
    FIXED_FINE_NOTICE = "fixed_fine_notice"  # הודעה על קנס
    CONDITIONAL_FINE = "conditional_fine"  # קנס מותנה
    ADMINISTRATIVE_FINE = "administrative_fine"  # קנס מנהלי
    COURT_SUMMONS = "court_summons"  # הזמנה למשפט
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class ClassificationResult:
    fine_type: FineType
    legal_notice_type: LegalNoticeType
    evidence: list[str]
    confidence: float
    needs_user_confirmation: bool
    original_violation_code: str | None = None
    original_violation_reason: str | None = None
    original_amount: int | None = None


def _normalize(text: str) -> str:
    return unicodedata.normalize("NFKC", text.strip().lower())


_SCOOTER_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"קורקינט"),
    re.compile(r"קורקנט"),
    re.compile(r"scooter", re.IGNORECASE),
]

_EBIKE_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"אופניים\s*חשמלי"),
    re.compile(r"אופניים חשמליים"),
    re.compile(r"e[- ]?bik", re.IGNORECASE),
]

_BUS_LANE_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"נתיב\s*תחבורה\s*ציבורית"),
    re.compile(r"נת\"צ"),
    re.compile(r"bus\s*lane", re.IGNORECASE),
]

_PARKING_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"חניי?ה"),
    re.compile(r"חניה אסורה"),
    re.compile(r"חניה במקום אסור"),
    re.compile(r"עמד ללא תשלום"),
    re.compile(r"חנה בלי היתר"),
    re.compile(r"עמד באיסור"),
    re.compile(r"parking", re.IGNORECASE),
]

_MUNICIPAL_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"עירוני"),
    re.compile(r"פיקוח\s*עירוני"),
    re.compile(r"municipal", re.IGNORECASE),
]

# Violation codes known to map to specific fine types (Tel Aviv patterns).
_CODE_TYPE_MAP: dict[str, FineType] = {}
# Codes starting with certain prefixes
_CODE_PREFIX_MAP: list[tuple[str, FineType]] = [
    ("1131", FineType.PARKING),
    ("1132", FineType.PARKING),
    ("1133", FineType.PARKING),
    ("1134", FineType.PARKING),
    ("1253", FineType.BUS_LANE),
    ("1376", FineType.SCOOTER),
]


def _match_patterns(text: str, patterns: list[re.Pattern[str]]) -> bool:
    return any(p.search(text) for p in patterns)


def classify_fine(
    violation_code: str | None = None,
    violation_reason: str | None = None,
    amount: int | None = None,
    legal_notice_text: str | None = None,
) -> ClassificationResult:
    evidence: list[str] = []
    fine_type = FineType.UNKNOWN
    confidence = 0.0
    needs_confirmation = True
    notice_type = LegalNoticeType.UNKNOWN

    norm_reason = _normalize(violation_reason or "")
    norm_code = (violation_code or "").strip()
    norm_notice = _normalize(legal_notice_text or "")

    # Step 1: classify from violation code prefix
    if norm_code:
        for prefix, ft in _CODE_PREFIX_MAP:
            if norm_code.startswith(prefix):
                fine_type = ft
                confidence = 0.8
                evidence.append(f"code_prefix:{prefix}")
                break
        if norm_code in _CODE_TYPE_MAP:
            fine_type = _CODE_TYPE_MAP[norm_code]
            confidence = 0.9
            evidence.append(f"code_exact:{norm_code}")

    # Step 2: classify from violation reason text
    if norm_reason:
        text_matches: list[tuple[FineType, str]] = []
        if _match_patterns(norm_reason, _SCOOTER_PATTERNS):
            text_matches.append((FineType.SCOOTER, "reason_text:scooter"))
        if _match_patterns(norm_reason, _EBIKE_PATTERNS):
            text_matches.append((FineType.ELECTRIC_BICYCLE, "reason_text:ebike"))
        if _match_patterns(norm_reason, _BUS_LANE_PATTERNS):
            text_matches.append((FineType.BUS_LANE, "reason_text:bus_lane"))
        if _match_patterns(norm_reason, _PARKING_PATTERNS):
            text_matches.append((FineType.PARKING, "reason_text:parking"))
        if _match_patterns(norm_reason, _MUNICIPAL_PATTERNS):
            text_matches.append((FineType.MUNICIPAL_ENFORCEMENT, "reason_text:municipal"))

        if len(text_matches) == 1:
            matched_type, matched_evidence = text_matches[0]
            if fine_type == FineType.UNKNOWN or fine_type == matched_type:
                fine_type = matched_type
                confidence = max(confidence, 0.7)
                evidence.append(matched_evidence)
            elif fine_type != matched_type:
                evidence.append(f"conflict:{matched_evidence}_vs_{fine_type.value}")
                confidence = min(confidence, 0.4)
        elif len(text_matches) > 1:
            evidence.extend(f"ambiguous:{e}" for _, e in text_matches)
            confidence = min(confidence, 0.3)

    # Step 3: classify legal notice type
    if norm_notice:
        if "דוח חניה" in norm_notice or "דוח חנייה" in norm_notice:
            notice_type = LegalNoticeType.PARKING_REPORT
            evidence.append("notice:parking_report")
        elif "הודעה על קנס" in norm_notice:
            notice_type = LegalNoticeType.FIXED_FINE_NOTICE
            evidence.append("notice:fixed_fine_notice")
        elif "קנס מותנה" in norm_notice:
            notice_type = LegalNoticeType.CONDITIONAL_FINE
            evidence.append("notice:conditional_fine")
        elif "קנס מנהלי" in norm_notice:
            notice_type = LegalNoticeType.ADMINISTRATIVE_FINE
            evidence.append("notice:administrative_fine")
        elif "הזמנה" in norm_notice:
            notice_type = LegalNoticeType.COURT_SUMMONS
            evidence.append("notice:court_summons")

    # Determine if user confirmation is needed
    if fine_type == FineType.UNKNOWN:
        needs_confirmation = True
    elif confidence >= 0.8 and len(evidence) >= 2:
        needs_confirmation = False
    else:
        needs_confirmation = True

    return ClassificationResult(
        fine_type=fine_type,
        legal_notice_type=notice_type,
        evidence=evidence,
        confidence=confidence,
        needs_user_confirmation=needs_confirmation,
        original_violation_code=violation_code,
        original_violation_reason=violation_reason,
        original_amount=amount,
    )
