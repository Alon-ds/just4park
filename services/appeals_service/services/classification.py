"""Fine classification from extracted ticket fields (APP-201).

Classifies a ticket into a fine type and optionally identifies the enforcement
domain.  Classification is deterministic and evidence-based: when the extracted
fields do not contain enough information, the result is ``unknown``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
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
    PARKING: "חנייה",
    SCOOTER: "קורקינט/אופניים",
    MUNICIPAL_ENFORCEMENT: "אכיפת עיריית",
    UNSUPPORTED: "סוג לא נתמך",
    UNKNOWN: "לא ידוע",
}

# ---------------------------------------------------------------------------
# Classification rules — violation code patterns
# ---------------------------------------------------------------------------

# Israeli parking violation codes are typically section 72 of the municipal
# bylaws.  Scooter/e-bike violations fall under different sections.
_PARKING_CODE_RE = re.compile(r"^72\b", re.IGNORECASE)
_SCOOTER_CODE_RE = re.compile(r"^(55|56|57)\b", re.IGNORECASE)
_MUNICIPAL_CODE_RE = re.compile(r"^(228|229|230|231)\b", re.IGNORECASE)

# Keyword patterns in violation reason (Hebrew)
_PARKING_KEYWORDS = (
    "חנייה",
    "חנה",
    "חניה",
    "חניות",
    "עמידה",
    "חניון",
    "רכב",
)

_SCOOTER_KEYWORDS = (
    "קורקינט",
    "אופניים",
    "קורקינט חשמלי",
    "scooter",
    "אופנוע",
)

_MUNICIPAL_KEYWORDS = (
    "פסולת",
    "בנייה",
    "רעש",
    "לכלוך",
    "שלט",
    "שלטים",
    "גיזום",
)


@dataclass(frozen=True)
class Classification:
    fine_type: str
    confidence: float
    evidence: str


def classify_fine(fields: dict[str, Any]) -> Classification:
    """Classify a fine from extracted ticket fields.

    ``fields`` is the extraction output: ``{name: {"value": ..., "confidence": ...}}``.
    """
    code = _field_value(fields, "violation_code")
    reason = _field_value(fields, "violation_reason")

    # 1. Try violation code (highest confidence).
    if code:
        if _PARKING_CODE_RE.search(code):
            return Classification(PARKING, 0.95, f"violation_code={code}")
        if _SCOOTER_CODE_RE.search(code):
            return Classification(SCOOTER, 0.95, f"violation_code={code}")
        if _MUNICIPAL_CODE_RE.search(code):
            return Classification(MUNICIPAL_ENFORCEMENT, 0.90, f"violation_code={code}")

    # 2. Try violation reason keywords.
    if reason:
        lower = reason.lower()
        if any(k in lower for k in _SCOOTER_KEYWORDS):
            return Classification(SCOOTER, 0.80, "violation_reason contains scooter keyword")
        if any(k in lower for k in _PARKING_KEYWORDS):
            return Classification(PARKING, 0.80, "violation_reason contains parking keyword")
        if any(k in lower for k in _MUNICIPAL_KEYWORDS):
            return Classification(
                MUNICIPAL_ENFORCEMENT, 0.70, "violation_reason contains municipal keyword"
            )

    # 3. If we have a code that didn't match any pattern, it's unsupported.
    if code:
        return Classification(UNSUPPORTED, 0.60, f"unrecognized violation_code={code}")

    return Classification(UNKNOWN, 0.0, "insufficient evidence")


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
