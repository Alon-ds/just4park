"""Conservative ticket classification, independent of legal procedure selection.

Classification identifies document families only. It never maps a family to a legal rule,
appeal ground, deadline, route, or filing procedure.
"""

import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Any


class TicketKind(StrEnum):
    """The kinds of ticket the system recognizes: regular parking, scooter, electric bicycle, bus
    lane, municipal enforcement, administrative fine, police, or unknown or unsupported.
    """

    PARKING = "regular_parking_ticket"
    SCOOTER = "scooter_ticket"
    E_BIKE = "electric_bicycle_ticket"
    BUS_LANE = "public_transportation_lane_ticket"
    MUNICIPAL = "municipal_enforcement_ticket"
    ADMINISTRATIVE_FINE = "administrative_fine"
    POLICE = "police_ticket"
    UNKNOWN = "unknown"
    UNSUPPORTED = "unsupported"


class ClassificationStatus(StrEnum):
    """The outcome of classifying a ticket: classified, unknown, unsupported, or conflict (evidence
    points to different kinds).
    """

    CLASSIFIED = "classified"
    UNKNOWN = "unknown"
    UNSUPPORTED = "unsupported"
    CONFLICT = "conflict"


@dataclass(frozen=True)
class Classification:
    """The result of classifying a ticket by fixed rules: the status and kind, the candidates and
    conflicts, the evidence, whether it is uncertain, and whether the kind is supported.
    """

    status: ClassificationStatus
    kind: TicketKind
    candidates: tuple[TicketKind, ...]
    normalized_authority: str | None
    conflicts: tuple[str, ...]
    evidence: tuple[str, ...] = ()
    provenance: str = "deterministic_rules"
    uncertain: bool = True
    supported: bool = False
    legal_procedure: None = None


_PATTERNS: tuple[tuple[TicketKind, re.Pattern[str]], ...] = (
    (TicketKind.SCOOTER, re.compile(r"\b(?:scooter|קורקינט(?:ים)?(?:\s+חשמלי(?:ים)?)?)\b", re.I)),
    (
        TicketKind.E_BIKE,
        re.compile(
            r"\b(?:electric\s*bike|e-bike|אופניים\s+חשמליים|רכיבה\s+(?:על\s+)?אופניים)\b", re.I
        ),
    ),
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
        TicketKind.POLICE,
        re.compile(r"\bpolice(?:\s+ticket|-issued\s+ticket)?\b|משטרת\s*ישראל|דוח\s*משטרה", re.I),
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
    offense_code: str | None = None,
    inspector_note: str | None = None,
    notice_type: str | None = None,
    location: str | None = None,
) -> Classification:
    """Decide what kind of ticket this is, using fixed text patterns. It is careful: when unsure, it
    says so.

    It looks for patterns in the ticket text, the violation reason, offense code, inspector note,
    notice type and vehicle type. Results: "unsupported" if the text matches a document family we do
    not handle; "conflict" if hints point to several kinds, the authority is unknown, or the
    authority does not match a Tel Aviv location; "unknown" if no pattern matches; otherwise
    "classified". A classified ticket is "supported" only if it is a parking, scooter, e-bike or
    municipal ticket from Tel Aviv.
    """
    from services.appeals_service.services.rules import normalize_authority

    sources = {
        "document": document_text,
        "violation_reason": violation_reason or "",
        "offense_code": offense_code or "",
        "inspector_note": inspector_note or "",
        "notice_type": notice_type or "",
        "vehicle_type": vehicle_type or "",
    }
    evidence_text = "\n".join(sources.values())
    candidates = tuple(kind for kind, pattern in _PATTERNS if pattern.search(evidence_text))
    evidence_items = tuple(
        f"{source}:{kind.value}"
        for kind, pattern in _PATTERNS
        for source, value in sources.items()
        if value and pattern.search(value)
    )
    normalized = normalize_authority(authority)
    if authority:
        evidence_items = (
            f"authority:{normalized or 'unmapped'}",
            *evidence_items,
        )
    conflicts: list[str] = []

    if _UNSUPPORTED.search(evidence_text):
        return Classification(
            ClassificationStatus.UNSUPPORTED,
            TicketKind.UNSUPPORTED,
            candidates,
            normalized,
            ("unsupported_document_family",),
            evidence_items,
            uncertain=True,
        )
    if len(candidates) > 1:
        conflicts.append("multiple_ticket_families")
    if authority and normalized is None:
        conflicts.append("unknown_authority")
    if location and authority and normalized != "tel_aviv":
        from services.appeals_service.services.rules import location_identifies_tel_aviv

        if location_identifies_tel_aviv(location):
            conflicts.append("authority_location_conflict")
    if conflicts:
        return Classification(
            ClassificationStatus.CONFLICT,
            candidates[0] if len(candidates) == 1 else TicketKind.UNKNOWN,
            candidates,
            normalized,
            tuple(conflicts),
            evidence_items,
            uncertain=True,
        )
    if not candidates:
        return Classification(
            ClassificationStatus.UNKNOWN,
            TicketKind.UNKNOWN,
            (),
            normalized,
            (),
            evidence_items,
            uncertain=True,
        )
    supported = (
        candidates[0]
        in {TicketKind.PARKING, TicketKind.SCOOTER, TicketKind.E_BIKE, TicketKind.MUNICIPAL}
        and normalized == "tel_aviv"
    )
    return Classification(
        ClassificationStatus.CLASSIFIED,
        candidates[0],
        candidates,
        normalized,
        (),
        evidence_items,
        uncertain=False,
        supported=supported,
    )


def classification_dict(result: Classification) -> dict[str, Any]:
    """JSON-friendly safe contract; procedure is always null until verified separately."""
    return {
        "status": result.status.value,
        "kind": result.kind.value,
        "candidates": [candidate.value for candidate in result.candidates],
        "normalized_authority": result.normalized_authority,
        "conflicts": list(result.conflicts),
        "evidence": list(result.evidence),
        "provenance": result.provenance,
        "uncertain": result.uncertain,
        "supported": result.supported,
        "legal_procedure": None,
    }
