"""Conservative ticket classification, independent of legal procedure selection.

Classification identifies document families only. It never maps a family to a legal rule,
appeal ground, deadline, route, or filing procedure.
"""

import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Any


class TicketKind(StrEnum):
    PARKING = "regular_parking_ticket"
    SCOOTER = "scooter_ticket"
    E_BIKE = "electric_bicycle_ticket"
    BUS_LANE = "public_transportation_lane_ticket"
    MUNICIPAL = "municipal_enforcement_ticket"
    ADMINISTRATIVE_FINE = "administrative_fine"
    UNKNOWN = "unknown"
    UNSUPPORTED = "unsupported"


class ClassificationStatus(StrEnum):
    CLASSIFIED = "classified"
    UNKNOWN = "unknown"
    UNSUPPORTED = "unsupported"
    CONFLICT = "conflict"


@dataclass(frozen=True)
class Classification:
    status: ClassificationStatus
    kind: TicketKind
    candidates: tuple[TicketKind, ...]
    normalized_authority: str | None
    conflicts: tuple[str, ...]
    legal_procedure: None = None


_PATTERNS: tuple[tuple[TicketKind, re.Pattern[str]], ...] = (
    (TicketKind.SCOOTER, re.compile(r"\b(?:scooter|קורקינט)\b", re.I)),
    (TicketKind.E_BIKE, re.compile(r"\b(?:electric\s*bike|e-bike|אופניים\s*חשמליים)\b", re.I)),
    (
        TicketKind.BUS_LANE,
        re.compile(r"\b(?:bus\s*lane|נת\u05d9\u05d1\s*תחבורה\s*ציבורית|נת\u05e6)\b", re.I),
    ),
    (TicketKind.MUNICIPAL, re.compile(r"\b(?:municipal\s*enforcement|אכיפה\s*עירונית)\b", re.I)),
    (
        TicketKind.ADMINISTRATIVE_FINE,
        re.compile(r"\b(?:administrative\s*fine|קנס\s*מינהלי)\b", re.I),
    ),
    (
        TicketKind.PARKING,
        re.compile(r"\b(?:parking(?:\s*ticket|\s*violation)?|דוח\s*חניה)\b|חניה", re.I),
    ),
)

_UNSUPPORTED = re.compile(r"\b(?:court\s*judgment|criminal\s*charge|דו\u05d7\s*פלילי)\b", re.I)


def classify_ticket(
    *,
    document_text: str = "",
    authority: str | None = None,
    violation_reason: str | None = None,
    vehicle_type: str | None = None,
) -> Classification:
    """Return a conservative type label; conflicting hints remain unresolved."""
    from services.appeals_service.services.rules import normalize_authority

    evidence = "\n".join((document_text, violation_reason or "", vehicle_type or ""))
    candidates = tuple(kind for kind, pattern in _PATTERNS if pattern.search(evidence))
    normalized = normalize_authority(authority)
    conflicts: list[str] = []

    if _UNSUPPORTED.search(evidence):
        return Classification(
            ClassificationStatus.UNSUPPORTED,
            TicketKind.UNSUPPORTED,
            candidates,
            normalized,
            ("unsupported_document_family",),
        )
    if len(candidates) > 1:
        conflicts.append("multiple_ticket_families")
    if authority and normalized is None:
        conflicts.append("unknown_authority")
    if conflicts:
        return Classification(
            ClassificationStatus.CONFLICT,
            TicketKind.UNKNOWN,
            candidates,
            normalized,
            tuple(conflicts),
        )
    if not candidates:
        return Classification(
            ClassificationStatus.UNKNOWN,
            TicketKind.UNKNOWN,
            (),
            normalized,
            (),
        )
    return Classification(
        ClassificationStatus.CLASSIFIED,
        candidates[0],
        candidates,
        normalized,
        (),
    )


def classification_dict(result: Classification) -> dict[str, Any]:
    """JSON-friendly safe contract; procedure is always null until verified separately."""
    return {
        "status": result.status.value,
        "kind": result.kind.value,
        "candidates": [candidate.value for candidate in result.candidates],
        "normalized_authority": result.normalized_authority,
        "conflicts": list(result.conflicts),
        "legal_procedure": None,
    }
