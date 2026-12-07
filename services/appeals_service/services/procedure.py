"""APP-209: Legal procedure selection engine.

Deterministic engine that selects the appropriate appeal procedure based on
authority, classification, notice type, dates and applicable rules."""

from dataclasses import dataclass, field
from datetime import date
from typing import Any

from services.appeals_service.rules.procedures.tel_aviv import (
    TEL_AVIV_PROCEDURES,
    ProcedureRule,
)
from services.appeals_service.services.classification import (
    ClassificationResult,
    FineType,
    LegalNoticeType,
)
from services.appeals_service.services.rules import (
    AUTHORITIES,
    DeadlineCheck,
    check_deadline,
    resolve_authority,
)


@dataclass(frozen=True)
class MissingInfo:
    field_name: str
    reason: str
    blocking: bool


@dataclass(frozen=True)
class ProcedureSelection:
    available_procedures: tuple[str, ...]
    selected_rule: ProcedureRule | None
    rule_version: str | None
    missing_info: list[MissingInfo]
    official_form_url: str | None
    deadline: DeadlineCheck
    source_citations: list[dict[str, str]]
    required_documents: tuple[str, ...]
    needs_human_confirmation: bool
    unsupported_reason: str | None = None


_ALL_PROCEDURES: list[ProcedureRule] = [*TEL_AVIV_PROCEDURES]


def select_procedure(
    authority_key: str | None,
    classification: ClassificationResult,
    legal_notice_type: LegalNoticeType | None = None,
    violation_code: str | None = None,
    violation_date: date | None = None,
    issue_date: date | None = None,
    receipt_date: date | None = None,
    fine_amount: int | None = None,
    today: date | None = None,
) -> ProcedureSelection:
    today = today or date.today()
    missing: list[MissingInfo] = []
    citations: list[dict[str, str]] = []

    # Validate authority
    if not authority_key:
        return ProcedureSelection(
            available_procedures=(),
            selected_rule=None,
            rule_version=None,
            missing_info=[MissingInfo("authority", "Authority is required", blocking=True)],
            official_form_url=None,
            deadline=DeadlineCheck(deadline=None, days_left=None, status="unknown"),
            source_citations=[],
            required_documents=(),
            needs_human_confirmation=True,
            unsupported_reason="Authority not provided",
        )

    auth_match = resolve_authority(authority_key)
    if not auth_match.recognized:
        return ProcedureSelection(
            available_procedures=(),
            selected_rule=None,
            rule_version=None,
            missing_info=[],
            official_form_url=None,
            deadline=DeadlineCheck(deadline=None, days_left=None, status="unknown"),
            source_citations=[],
            required_documents=(),
            needs_human_confirmation=True,
            unsupported_reason=f"Authority not recognized: {authority_key}",
        )

    resolved_key = auth_match.key
    if not auth_match.has_verified_procedures:
        return ProcedureSelection(
            available_procedures=(),
            selected_rule=None,
            rule_version=None,
            missing_info=[],
            official_form_url=None,
            deadline=DeadlineCheck(deadline=None, days_left=None, status="unknown"),
            source_citations=[],
            required_documents=(),
            needs_human_confirmation=True,
            unsupported_reason=(
                f"Authority {resolved_key} is recognized but does not have verified procedures yet"
            ),
        )

    # Validate dates
    if not violation_date:
        missing.append(MissingInfo("violation_date", "Violation date is required", blocking=True))

    fine_type_str = classification.fine_type.value

    # Find matching procedure rules
    reference_date = violation_date or issue_date or today
    candidates = _find_matching_rules(
        resolved_key, fine_type_str, legal_notice_type, reference_date
    )

    if not candidates:
        # No enabled rule matches — fine type may be unsupported for this authority
        deadline = _compute_deadline(
            violation_date,
            issue_date,
            receipt_date,
            None,
            resolved_key,
            fine_type_str,
            legal_notice_type,
            today,
        )
        return ProcedureSelection(
            available_procedures=(),
            selected_rule=None,
            rule_version=None,
            missing_info=missing,
            official_form_url=None,
            deadline=deadline,
            source_citations=[],
            required_documents=(),
            needs_human_confirmation=True,
            unsupported_reason=(
                f"No verified procedure for {fine_type_str} fines in {resolved_key} at this time"
            ),
        )

    # Select best matching rule (most specific)
    best = _select_best_rule(candidates, fine_type_str, legal_notice_type)
    deadline = _compute_deadline(
        violation_date,
        issue_date,
        receipt_date,
        None,
        resolved_key,
        fine_type_str,
        legal_notice_type,
        today,
    )

    citations.append(
        {
            "rule_id": best.rule_id,
            "source_url": best.source_url,
            "last_verified": str(best.last_verified),
            "review_status": best.review_status,
        }
    )

    needs_confirmation = (
        classification.needs_user_confirmation or best.review_status != "verified" or bool(missing)
    )

    return ProcedureSelection(
        available_procedures=best.available_procedures,
        selected_rule=best,
        rule_version=best.rule_id,
        missing_info=missing,
        official_form_url=best.official_form_url,
        deadline=deadline,
        source_citations=citations,
        required_documents=best.required_documents,
        needs_human_confirmation=needs_confirmation,
    )


def _find_matching_rules(
    authority: str | None,
    fine_type: str,
    notice_type: LegalNoticeType | None,
    reference_date: date,
) -> list[ProcedureRule]:
    results = []
    for rule in _ALL_PROCEDURES:
        if not rule.enabled:
            continue
        if rule.authority != authority:
            continue
        if rule.applicable_fine_types and fine_type not in rule.applicable_fine_types:
            continue
        if rule.legal_notice_type and notice_type and rule.legal_notice_type != notice_type.value:
            continue
        if rule.effective_from and reference_date < rule.effective_from:
            continue
        if rule.effective_until and reference_date > rule.effective_until:
            continue
        results.append(rule)
    return results


def _select_best_rule(
    candidates: list[ProcedureRule],
    fine_type: str,
    notice_type: LegalNoticeType | None,
) -> ProcedureRule:
    def score(rule: ProcedureRule) -> int:
        s = 0
        if rule.applicable_fine_types and fine_type in rule.applicable_fine_types:
            s += 2
        if rule.legal_notice_type and notice_type and rule.legal_notice_type == notice_type.value:
            s += 1
        if rule.review_status == "verified":
            s += 4
        return s

    return max(candidates, key=score)


def _compute_deadline(
    violation_date: date | None,
    issue_date: date | None,
    receipt_date: date | None,
    payment_deadline_date: date | None,
    authority: str | None,
    fine_type: str | None,
    notice_type: LegalNoticeType | None,
    today: date,
) -> DeadlineCheck:
    if not violation_date:
        return DeadlineCheck(deadline=None, days_left=None, status="unknown")
    return check_deadline(
        violation_date,
        today,
        issue_date=issue_date,
        receipt_date=receipt_date,
        payment_deadline_date=payment_deadline_date,
        authority=authority,
        fine_type=fine_type,
        legal_notice_type=notice_type.value if notice_type else None,
    )
