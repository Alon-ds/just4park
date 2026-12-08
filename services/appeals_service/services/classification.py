"""Fine classification from extracted ticket fields (APP-201).

Classifies a ticket into a fine type and optionally identifies the enforcement
domain.  Classification is deterministic and evidence-based: when the extracted
fields do not contain enough information, the result is ``unknown``.
"""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass, field
from typing import Any

# ---------------------------------------------------------------------------
# Fine types
# ---------------------------------------------------------------------------

PARKING = "parking"
SCOOTER = "scooter"
MUNICIPAL_ENFORCEMENT = "municipal_enforcement"
UNSUPPORTED = "unsupported"
UNKNOWN = "unknown"

FINE_TYPE_LABELS: dict[str, str] = {
    PARKING: "\u05d7\u05e0\u05d9\u05d9\u05d4",
    SCOOTER: "\u05e7\u05d5\u05e8\u05e7\u05d9\u05e0\u05d8/\u05d0\u05d5\u05e4\u05e0\u05d9\u05d9\u05dd",
    MUNICIPAL_ENFORCEMENT: "\u05d0\u05db\u05d9\u05e4\u05ea \u05e2\u05d9\u05e8\u05d9\u05ea",
    UNSUPPORTED: "\u05e1\u05d5\u05d2 \u05dc\u05d0 \u05e0\u05ea\u05de\u05da",
    UNKNOWN: "\u05dc\u05d0 \u05d9\u05d3\u05d5\u05e2",
}


class ClassificationStatus(enum.StrEnum):
    CLASSIFIED = "classified"
    AMBIGUOUS = "ambiguous"
    UNKNOWN = "unknown"
    UNSUPPORTED = "unsupported"
    REQUIRES_CONFIRMATION = "requires_confirmation"


# ---------------------------------------------------------------------------
# Classification rules — violation code patterns
# ---------------------------------------------------------------------------

# [UNVERIFIED] These code patterns are commonly associated with specific
# violation types but have not been independently verified against official
# municipal regulations. The legal source for sections 72, 55-57, 228-231
# needs confirmation.
_PARKING_CODE_RE = re.compile(r"^72\b", re.IGNORECASE)
_SCOOTER_CODE_RE = re.compile(r"^(55|56|57)\b", re.IGNORECASE)
_MUNICIPAL_CODE_RE = re.compile(r"^(228|229|230|231)\b", re.IGNORECASE)

_CODE_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (_PARKING_CODE_RE, PARKING),
    (_SCOOTER_CODE_RE, SCOOTER),
    (_MUNICIPAL_CODE_RE, MUNICIPAL_ENFORCEMENT),
]

# Keyword patterns in violation reason (Hebrew)
_PARKING_KEYWORDS = (
    "\u05d7\u05e0\u05d9\u05d9\u05d4",
    "\u05d7\u05e0\u05d4",
    "\u05d7\u05e0\u05d9\u05d4",
    "\u05d7\u05e0\u05d9\u05d5\u05ea",
    "\u05e2\u05de\u05d9\u05d3\u05d4",
    "\u05d7\u05e0\u05d9\u05d5\u05df",
    "\u05e8\u05db\u05d1",
)

_SCOOTER_KEYWORDS = (
    "\u05e7\u05d5\u05e8\u05e7\u05d9\u05e0\u05d8",
    "\u05d0\u05d5\u05e4\u05e0\u05d9\u05d9\u05dd",
    "\u05e7\u05d5\u05e8\u05e7\u05d9\u05e0\u05d8 \u05d7\u05e9\u05de\u05dc\u05d9",
    "scooter",
    "\u05d0\u05d5\u05e4\u05e0\u05d5\u05e2",
)

_MUNICIPAL_KEYWORDS = (
    "\u05e4\u05e1\u05d5\u05dc\u05ea",
    "\u05d1\u05e0\u05d9\u05d9\u05d4",
    "\u05e8\u05e2\u05e9",
    "\u05dc\u05db\u05dc\u05d5\u05da",
    "\u05e9\u05dc\u05d8",
    "\u05e9\u05dc\u05d8\u05d9\u05dd",
    "\u05d2\u05d9\u05d6\u05d5\u05dd",
)

_KEYWORD_GROUPS: list[tuple[tuple[str, ...], str]] = [
    (_SCOOTER_KEYWORDS, SCOOTER),
    (_PARKING_KEYWORDS, PARKING),
    (_MUNICIPAL_KEYWORDS, MUNICIPAL_ENFORCEMENT),
]


@dataclass(frozen=True)
class Classification:
    fine_type: str
    status: ClassificationStatus
    method: str  # "code" | "keyword" | "none"
    evidence: list[str] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)
    requires_confirmation: bool = False


def classify_fine(fields: dict[str, Any]) -> Classification:
    """Classify a fine from extracted ticket fields.

    ``fields`` is the extraction output: ``{name: {"value": ..., "confidence": ...}}``.
    """
    code = _field_value(fields, "violation_code")
    reason = _field_value(fields, "violation_reason")

    code_type = _classify_by_code(code)
    keyword_type = _classify_by_keyword(reason)

    # Detect conflicts between code-based and keyword-based classification.
    if code_type and keyword_type and code_type != keyword_type:
        return Classification(
            fine_type=code_type,
            status=ClassificationStatus.AMBIGUOUS,
            method="code",
            evidence=[f"violation_code={code}", f"keyword_match={keyword_type}"],
            conflicts=[f"Code suggests {code_type} but description suggests {keyword_type}"],
            requires_confirmation=True,
        )

    if code_type:
        return Classification(
            fine_type=code_type,
            status=ClassificationStatus.CLASSIFIED,
            method="code",
            evidence=[f"violation_code={code}"],
        )

    if keyword_type:
        return Classification(
            fine_type=keyword_type,
            status=ClassificationStatus.REQUIRES_CONFIRMATION,
            method="keyword",
            evidence=["keyword_match in violation_reason"],
            requires_confirmation=True,
        )

    if code:
        return Classification(
            fine_type=UNSUPPORTED,
            status=ClassificationStatus.UNSUPPORTED,
            method="code",
            evidence=[f"unrecognized violation_code={code}"],
        )

    return Classification(
        fine_type=UNKNOWN,
        status=ClassificationStatus.UNKNOWN,
        method="none",
        evidence=["insufficient evidence"],
    )


def _classify_by_code(code: str | None) -> str | None:
    if not code:
        return None
    for pattern, fine_type in _CODE_PATTERNS:
        if pattern.search(code):
            return fine_type
    return None


def _classify_by_keyword(reason: str | None) -> str | None:
    if not reason:
        return None
    lower = reason.lower()
    for keywords, fine_type in _KEYWORD_GROUPS:
        if any(k in lower for k in keywords):
            return fine_type
    return None


def _field_value(fields: dict[str, Any], name: str) -> str | None:
    """Extract a non-empty string value from a fields dict."""
    entry = fields.get(name)
    if not isinstance(entry, dict):
        return None
    val = entry.get("value")
    if val is None:
        return None
    val = str(val).strip()
    return val or None
