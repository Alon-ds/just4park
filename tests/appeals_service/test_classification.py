"""APP-213: Tests for fine classification (APP-207)."""

import pytest

from services.appeals_service.services.classification import (
    ClassificationResult,
    FineType,
    LegalNoticeType,
    classify_fine,
)


class TestParkingClassification:
    def test_parking_from_reason_text(self) -> None:
        result = classify_fine(violation_reason="חניה אסורה")
        assert result.fine_type == FineType.PARKING
        assert "reason_text:parking" in result.evidence

    def test_parking_from_code_prefix(self) -> None:
        result = classify_fine(violation_code="1131001")
        assert result.fine_type == FineType.PARKING
        assert any("code_prefix:1131" in e for e in result.evidence)

    def test_parking_from_code_and_reason(self) -> None:
        result = classify_fine(
            violation_code="1132003",
            violation_reason="עמד ללא תשלום",
        )
        assert result.fine_type == FineType.PARKING
        assert result.confidence >= 0.7

    def test_parking_english(self) -> None:
        result = classify_fine(violation_reason="illegal parking on sidewalk")
        assert result.fine_type == FineType.PARKING


class TestScooterClassification:
    def test_scooter_from_reason(self) -> None:
        result = classify_fine(violation_reason="קורקינט על המדרכה")
        assert result.fine_type == FineType.SCOOTER

    def test_scooter_from_code(self) -> None:
        result = classify_fine(violation_code="1376001")
        assert result.fine_type == FineType.SCOOTER

    def test_scooter_english(self) -> None:
        result = classify_fine(violation_reason="scooter violation")
        assert result.fine_type == FineType.SCOOTER


class TestEBikeClassification:
    def test_ebike_from_reason(self) -> None:
        result = classify_fine(violation_reason="אופניים חשמליים על המדרכה")
        assert result.fine_type == FineType.ELECTRIC_BICYCLE


class TestBusLaneClassification:
    def test_bus_lane_from_reason(self) -> None:
        result = classify_fine(violation_reason="נסיעה בנתיב תחבורה ציבורית")
        assert result.fine_type == FineType.BUS_LANE

    def test_bus_lane_from_code(self) -> None:
        result = classify_fine(violation_code="1253001")
        assert result.fine_type == FineType.BUS_LANE


class TestMunicipalClassification:
    def test_municipal_from_reason(self) -> None:
        result = classify_fine(violation_reason="עבירה על פיקוח עירוני")
        assert result.fine_type == FineType.MUNICIPAL_ENFORCEMENT


class TestUnknownClassification:
    def test_unknown_when_empty(self) -> None:
        result = classify_fine()
        assert result.fine_type == FineType.UNKNOWN
        assert result.needs_user_confirmation is True

    def test_unknown_unrecognized_text(self) -> None:
        result = classify_fine(violation_reason="something unrecognized")
        assert result.fine_type == FineType.UNKNOWN


class TestLegalNoticeType:
    def test_parking_report(self) -> None:
        result = classify_fine(legal_notice_text="דוח חניה מספר 123")
        assert result.legal_notice_type == LegalNoticeType.PARKING_REPORT

    def test_fixed_fine_notice(self) -> None:
        result = classify_fine(legal_notice_text="הודעה על קנס מנהלי")
        assert result.legal_notice_type == LegalNoticeType.FIXED_FINE_NOTICE

    def test_conditional_fine(self) -> None:
        result = classify_fine(legal_notice_text="קנס מותנה")
        assert result.legal_notice_type == LegalNoticeType.CONDITIONAL_FINE

    def test_unknown_notice(self) -> None:
        result = classify_fine(legal_notice_text="something else")
        assert result.legal_notice_type == LegalNoticeType.UNKNOWN


class TestAmbiguousClassification:
    def test_conflicting_code_and_reason(self) -> None:
        result = classify_fine(
            violation_code="1253001",  # bus lane code
            violation_reason="חניה אסורה",  # parking reason
        )
        # Code takes priority but conflict is noted
        assert any("conflict" in e for e in result.evidence)

    def test_confidence_low_on_conflict(self) -> None:
        result = classify_fine(
            violation_code="1253001",
            violation_reason="חניה אסורה",
        )
        assert result.confidence <= 0.5


class TestOriginalPreservation:
    def test_preserves_original_values(self) -> None:
        result = classify_fine(
            violation_code="1131001",
            violation_reason="חניה אסורה",
            amount=250,
        )
        assert result.original_violation_code == "1131001"
        assert result.original_violation_reason == "חניה אסורה"
        assert result.original_amount == 250


class TestConfirmationRequirements:
    def test_no_confirmation_high_confidence_multiple_evidence(self) -> None:
        result = classify_fine(
            violation_code="1131001",
            violation_reason="חניה אסורה",
        )
        assert result.needs_user_confirmation is False

    def test_confirmation_needed_low_confidence(self) -> None:
        result = classify_fine(violation_reason="משהו לא ברור")
        assert result.needs_user_confirmation is True
