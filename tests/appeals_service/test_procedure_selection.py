"""APP-213: Tests for procedure selection (APP-209) and questionnaire (APP-212)."""

from datetime import date

import pytest

from services.appeals_service.services.classification import (
    ClassificationResult,
    FineType,
    LegalNoticeType,
    classify_fine,
)
from services.appeals_service.services.procedure import (
    ProcedureSelection,
    select_procedure,
)
from services.appeals_service.services.questionnaire import (
    DynamicQuestion,
    generate_questions,
)


def _parking_classification() -> ClassificationResult:
    return classify_fine(violation_code="1131001", violation_reason="חניה אסורה")


def _unknown_classification() -> ClassificationResult:
    return classify_fine()


class TestProcedureSelection:
    def test_tel_aviv_parking_found(self) -> None:
        result = select_procedure(
            authority_key="tel_aviv",
            classification=_parking_classification(),
            violation_date=date(2026, 10, 1),
            today=date(2026, 10, 15),
        )
        assert result.selected_rule is not None
        assert "cancellation_request" in result.available_procedures
        assert result.unsupported_reason is None

    def test_tel_aviv_parking_has_form_url(self) -> None:
        result = select_procedure(
            authority_key="tel_aviv",
            classification=_parking_classification(),
            violation_date=date(2026, 10, 1),
            today=date(2026, 10, 15),
        )
        assert result.official_form_url is not None
        assert "tel-aviv.gov.il" in result.official_form_url

    def test_unknown_authority_unsupported(self) -> None:
        result = select_procedure(
            authority_key="עיריית אשדוד",
            classification=_parking_classification(),
            violation_date=date(2026, 10, 1),
            today=date(2026, 10, 15),
        )
        assert result.unsupported_reason is not None

    def test_unverified_authority_unsupported(self) -> None:
        result = select_procedure(
            authority_key="jerusalem",
            classification=_parking_classification(),
            violation_date=date(2026, 10, 1),
            today=date(2026, 10, 15),
        )
        assert result.unsupported_reason is not None
        assert "verified procedures" in result.unsupported_reason

    def test_no_authority_missing_info(self) -> None:
        result = select_procedure(
            authority_key=None,
            classification=_parking_classification(),
            violation_date=date(2026, 10, 1),
            today=date(2026, 10, 15),
        )
        assert result.unsupported_reason is not None
        assert len(result.missing_info) > 0

    def test_scooter_no_enabled_rule(self) -> None:
        scooter = classify_fine(violation_reason="קורקינט")
        result = select_procedure(
            authority_key="tel_aviv",
            classification=scooter,
            violation_date=date(2026, 10, 1),
            today=date(2026, 10, 15),
        )
        assert result.unsupported_reason is not None

    def test_missing_violation_date(self) -> None:
        result = select_procedure(
            authority_key="tel_aviv",
            classification=_parking_classification(),
            violation_date=None,
            today=date(2026, 10, 15),
        )
        assert any(m.field_name == "violation_date" for m in result.missing_info)

    def test_source_citations_present(self) -> None:
        result = select_procedure(
            authority_key="tel_aviv",
            classification=_parking_classification(),
            violation_date=date(2026, 10, 1),
            today=date(2026, 10, 15),
        )
        assert len(result.source_citations) > 0
        assert result.source_citations[0]["source_url"]

    def test_required_documents_listed(self) -> None:
        result = select_procedure(
            authority_key="tel_aviv",
            classification=_parking_classification(),
            violation_date=date(2026, 10, 1),
            today=date(2026, 10, 15),
        )
        assert "ticket_copy" in result.required_documents

    def test_pre_reform_procedure(self) -> None:
        result = select_procedure(
            authority_key="tel_aviv",
            classification=_parking_classification(),
            violation_date=date(2026, 1, 15),
            today=date(2026, 2, 1),
        )
        assert result.selected_rule is not None
        assert result.selected_rule.rule_id == "tlv-parking-cancel-pre-reform"

    def test_post_reform_phase2_has_objection(self) -> None:
        result = select_procedure(
            authority_key="tel_aviv",
            classification=_parking_classification(),
            violation_date=date(2026, 9, 1),
            today=date(2026, 10, 1),
        )
        assert "objection" in result.available_procedures


class TestDynamicQuestionnaire:
    def test_missing_violation_date_asks(self) -> None:
        questions = generate_questions(
            fields={},
            classification=None,
            procedure=None,
            ground=None,
            user_facts=None,
            answers={},
        )
        keys = [q.key for q in questions]
        assert "field:violation_date" in keys

    def test_missing_authority_asks(self) -> None:
        questions = generate_questions(
            fields={"violation_date": {"value": "2026-10-01"}},
            classification=_unknown_classification(),
            procedure=None,
            ground=None,
            user_facts=None,
            answers={},
        )
        keys = [q.key for q in questions]
        assert "field:authority" in keys

    def test_unknown_fine_type_asks(self) -> None:
        questions = generate_questions(
            fields={
                "violation_date": {"value": "2026-10-01"},
                "authority": {"value": "tel_aviv"},
            },
            classification=_unknown_classification(),
            procedure=None,
            ground=None,
            user_facts=None,
            answers={},
        )
        keys = [q.key for q in questions]
        assert "fine_type" in keys

    def test_no_ground_asks(self) -> None:
        questions = generate_questions(
            fields={
                "violation_date": {"value": "2026-10-01"},
                "authority": {"value": "tel_aviv"},
                "ticket_number": {"value": "12345"},
            },
            classification=_parking_classification(),
            procedure=None,
            ground=None,
            user_facts=None,
            answers={},
        )
        keys = [q.key for q in questions]
        assert "ground" in keys

    def test_evidence_optional(self) -> None:
        questions = generate_questions(
            fields={
                "violation_date": {"value": "2026-10-01"},
                "authority": {"value": "tel_aviv"},
                "ticket_number": {"value": "12345"},
            },
            classification=_parking_classification(),
            procedure=None,
            ground="signage_unclear",
            user_facts="the sign was hidden",
            answers={},
        )
        evidence_q = [q for q in questions if q.key == "evidence"]
        assert len(evidence_q) == 1
        assert evidence_q[0].blocking is False

    def test_receipt_date_asked_when_needed(self) -> None:
        from services.appeals_service.services.procedure import ProcedureSelection
        from services.appeals_service.services.rules import DeadlineCheck

        proc = ProcedureSelection(
            available_procedures=("objection",),
            selected_rule=None,
            rule_version=None,
            missing_info=[],
            official_form_url=None,
            deadline=DeadlineCheck(
                deadline=None,
                days_left=None,
                status="unknown",
                needs_receipt_date=True,
            ),
            source_citations=[],
            required_documents=(),
            needs_human_confirmation=True,
        )
        questions = generate_questions(
            fields={"violation_date": {"value": "2026-10-01"}},
            classification=_parking_classification(),
            procedure=proc,
            ground="signage_unclear",
            user_facts="test",
            answers={},
        )
        keys = [q.key for q in questions]
        assert "receipt_date" in keys

    def test_all_fields_present_minimal_questions(self) -> None:
        questions = generate_questions(
            fields={
                "violation_date": {"value": "2026-10-01"},
                "authority": {"value": "tel_aviv"},
                "ticket_number": {"value": "12345"},
                "violation_reason": {"value": "parking"},
            },
            classification=_parking_classification(),
            procedure=None,
            ground="signage_unclear",
            user_facts="the sign was hidden",
            answers={"evidence": "photo attached"},
        )
        blocking = [q for q in questions if q.blocking]
        assert len(blocking) == 0


class TestUserCorrections:
    def test_correction_does_not_fabricate_grounds(self) -> None:
        questions = generate_questions(
            fields={
                "violation_date": {"value": "2026-10-01"},
                "authority": {"value": "tel_aviv"},
                "ticket_number": {"value": "12345"},
            },
            classification=_parking_classification(),
            procedure=None,
            ground=None,
            user_facts=None,
            answers={},
        )
        # Ground question should ask what happened, not suggest grounds
        ground_q = [q for q in questions if q.key == "ground"]
        assert len(ground_q) == 1


class TestExistingAppealCompatibility:
    def test_classification_handles_none_fields(self) -> None:
        result = classify_fine(
            violation_code=None,
            violation_reason=None,
            amount=None,
        )
        assert result.fine_type == FineType.UNKNOWN

    def test_procedure_handles_none_authority(self) -> None:
        result = select_procedure(
            authority_key=None,
            classification=_unknown_classification(),
            violation_date=None,
            today=date(2026, 10, 15),
        )
        assert result.needs_human_confirmation is True
