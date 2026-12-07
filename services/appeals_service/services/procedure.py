"""Procedure selection: classification + authority -> applicable legal procedure.

Connects the classification engine to verified legal sources and selects
the appropriate appeal procedure (cancellation request, trial request, etc.).
Only procedures backed by verified legal sources are offered.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from datetime import date, timedelta

from services.appeals_service.services.classification import (
    MUNICIPAL_ENFORCEMENT,
    PARKING,
    SCOOTER,
    UNKNOWN,
    UNSUPPORTED,
    Classification,
    ClassificationStatus,
)
from services.appeals_service.services.legal_sources import (
    VerificationStatus,
    get_verified_sources,
)

PROCEDURE_VERSION = "2026-12-08"


class ProcedureType(enum.StrEnum):
    CANCELLATION_REQUEST = "cancellation_request"
    TRIAL_REQUEST = "trial_request"
    NONE = "none"


class SelectionStatus(enum.StrEnum):
    SELECTED = "selected"
    NO_VERIFIED_PROCEDURE = "no_verified_procedure"
    UNSUPPORTED_TYPE = "unsupported_type"
    UNKNOWN_TYPE = "unknown_type"
    NEEDS_RECEIPT_DATE = "needs_receipt_date"


@dataclass(frozen=True)
class ProcedureRule:
    rule_id: str
    authority: str
    fine_type: str
    procedure_type: ProcedureType
    deadline_days: int
    deadline_basis: str  # "receipt_date"
    legal_source_id: str
    description: str
    required_documents: tuple[str, ...] = ()
    effective_date: date | None = None
    expiration_date: date | None = None


@dataclass(frozen=True)
class ProcedureDeadline:
    deadline: date | None
    days_left: int | None
    status: str  # "ok" | "soon" | "passed" | "unknown"
    deadline_days: int
    basis: str


@dataclass(frozen=True)
class ProcedureSelection:
    status: SelectionStatus
    procedure: ProcedureRule | None = None
    deadline: ProcedureDeadline | None = None
    alternatives: list[ProcedureRule] = field(default_factory=list)
    reason: str = ""


DEADLINE_SOON_DAYS = 14

_RULES: list[ProcedureRule] = [
    ProcedureRule(
        rule_id="tlv-parking-cancel-30d",
        authority="tel_aviv",
        fine_type=PARKING,
        procedure_type=ProcedureType.CANCELLATION_REQUEST,
        deadline_days=30,
        deadline_basis="receipt_date",
        legal_source_id="tlv-cancel-page-2026",
        description="Request to cancel a parking fine within 30 days of receipt",
        required_documents=("ticket_image", "id_document"),
    ),
    ProcedureRule(
        rule_id="tlv-parking-trial-90d",
        authority="tel_aviv",
        fine_type=PARKING,
        procedure_type=ProcedureType.TRIAL_REQUEST,
        deadline_days=90,
        deadline_basis="receipt_date",
        legal_source_id="tlv-cancel-page-2026",
        description="Request for trial within 90 days of receipt",
        required_documents=("ticket_image", "id_document"),
    ),
]

PROCEDURE_RULES: dict[str, ProcedureRule] = {r.rule_id: r for r in _RULES}


def _compute_deadline(
    rule: ProcedureRule, receipt_date: date | None, today: date
) -> ProcedureDeadline:
    if receipt_date is None:
        return ProcedureDeadline(None, None, "unknown", rule.deadline_days, rule.deadline_basis)
    deadline = receipt_date + timedelta(days=rule.deadline_days)
    days_left = (deadline - today).days
    if days_left < 0:
        status = "passed"
    elif days_left <= DEADLINE_SOON_DAYS:
        status = "soon"
    else:
        status = "ok"
    return ProcedureDeadline(deadline, days_left, status, rule.deadline_days, rule.deadline_basis)


def select_procedure(
    classification: Classification,
    authority_key: str | None,
    receipt_date: date | None,
    today: date,
) -> ProcedureSelection:
    if classification.fine_type == UNKNOWN:
        return ProcedureSelection(
            status=SelectionStatus.UNKNOWN_TYPE,
            reason="Fine type could not be determined",
        )

    if classification.fine_type == UNSUPPORTED:
        return ProcedureSelection(
            status=SelectionStatus.UNSUPPORTED_TYPE,
            reason="Fine type is not supported",
        )

    if classification.status == ClassificationStatus.AMBIGUOUS:
        return ProcedureSelection(
            status=SelectionStatus.UNKNOWN_TYPE,
            reason="Classification is ambiguous; user confirmation required",
        )

    if authority_key is None:
        return ProcedureSelection(
            status=SelectionStatus.NO_VERIFIED_PROCEDURE,
            reason="Authority could not be resolved",
        )

    candidates = [
        r
        for r in _RULES
        if r.authority == authority_key
        and r.fine_type == classification.fine_type
        and _source_is_verified(r.legal_source_id)
    ]

    if not candidates:
        return ProcedureSelection(
            status=SelectionStatus.NO_VERIFIED_PROCEDURE,
            reason=f"No verified procedure for {authority_key}/{classification.fine_type}",
        )

    primary = candidates[0]
    alternatives = candidates[1:]

    if receipt_date is None:
        return ProcedureSelection(
            status=SelectionStatus.NEEDS_RECEIPT_DATE,
            procedure=primary,
            alternatives=alternatives,
            reason="Receipt date needed to calculate deadline",
        )

    deadline = _compute_deadline(primary, receipt_date, today)

    if deadline.status == "passed" and alternatives:
        for alt in alternatives:
            alt_deadline = _compute_deadline(alt, receipt_date, today)
            if alt_deadline.status != "passed":
                return ProcedureSelection(
                    status=SelectionStatus.SELECTED,
                    procedure=alt,
                    deadline=alt_deadline,
                    alternatives=[primary] + [a for a in alternatives if a != alt],
                    reason=f"Cancellation deadline passed; selected {alt.procedure_type.value}",
                )

    return ProcedureSelection(
        status=SelectionStatus.SELECTED,
        procedure=primary,
        deadline=deadline,
        alternatives=alternatives,
    )


def _source_is_verified(source_id: str) -> bool:
    from services.appeals_service.services.legal_sources import LEGAL_SOURCES

    src = LEGAL_SOURCES.get(source_id)
    return src is not None and src.verification_status == VerificationStatus.VERIFIED
