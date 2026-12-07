"""Tests for fine classification, authority normalization, deadlines and legal sources."""

from datetime import date

import pytest

from services.appeals_service.services.classification import (
    MUNICIPAL_ENFORCEMENT,
    PARKING,
    SCOOTER,
    UNKNOWN,
    UNSUPPORTED,
    ClassificationStatus,
    classify_fine,
)
from services.appeals_service.services.legal_sources import (
    LEGAL_SOURCES,
    VerificationStatus,
    get_verified_sources,
    is_claim_verified,
)
from services.appeals_service.services.rules import (
    AUTHORITY_SUPPORT,
    CANCEL_DEADLINE_DAYS,
    TRIAL_DEADLINE_DAYS,
    check_deadlines,
    normalize_authority,
)


def _fields(**kwargs: str | None) -> dict:
    return {k: {"value": v, "confidence": 0.9} for k, v in kwargs.items()}


# ---------------------------------------------------------------------------
# APP-201: Fine classification
# ---------------------------------------------------------------------------


class TestClassifyByCode:
    def test_parking_code_72a(self) -> None:
        result = classify_fine(_fields(violation_code="72(א)"))
        assert result.fine_type == PARKING
        assert result.status == ClassificationStatus.CLASSIFIED
        assert result.method == "code"

    def test_parking_code_72b(self) -> None:
        assert classify_fine(_fields(violation_code="72(ב)")).fine_type == PARKING

    def test_parking_code_72_plain(self) -> None:
        assert classify_fine(_fields(violation_code="72")).fine_type == PARKING

    def test_scooter_code_55(self) -> None:
        result = classify_fine(_fields(violation_code="55(ב)"))
        assert result.fine_type == SCOOTER
        assert result.status == ClassificationStatus.CLASSIFIED

    def test_scooter_code_56(self) -> None:
        assert classify_fine(_fields(violation_code="56")).fine_type == SCOOTER

    def test_municipal_code_228(self) -> None:
        result = classify_fine(_fields(violation_code="228"))
        assert result.fine_type == MUNICIPAL_ENFORCEMENT

    def test_unrecognized_code(self) -> None:
        result = classify_fine(_fields(violation_code="999"))
        assert result.fine_type == UNSUPPORTED
        assert result.status == ClassificationStatus.UNSUPPORTED

    def test_empty_code_no_reason(self) -> None:
        result = classify_fine(_fields(violation_code=None, violation_reason=None))
        assert result.fine_type == UNKNOWN
        assert result.status == ClassificationStatus.UNKNOWN


class TestClassifyByReason:
    def test_parking_keyword_hebrew(self) -> None:
        result = classify_fine(_fields(violation_code=None, violation_reason="חנייה במקום אסור"))
        assert result.fine_type == PARKING
        assert result.requires_confirmation is True

    def test_scooter_keyword(self) -> None:
        result = classify_fine(
            _fields(
                violation_code=None,
                violation_reason="נסיעה על מדרכה בקורקינט",
            )
        )
        assert result.fine_type == SCOOTER

    def test_municipal_keyword(self) -> None:
        result = classify_fine(_fields(violation_code=None, violation_reason="פסולת בנייה"))
        assert result.fine_type == MUNICIPAL_ENFORCEMENT

    def test_code_takes_precedence_over_reason(self) -> None:
        result = classify_fine(
            _fields(
                violation_code="72(א)",
                violation_reason="נסיעה בקורקינט",
            )
        )
        assert result.fine_type == PARKING
        assert result.status == ClassificationStatus.AMBIGUOUS
        assert len(result.conflicts) > 0

    def test_no_evidence(self) -> None:
        result = classify_fine(_fields())
        assert result.fine_type == UNKNOWN


class TestClassifyConflicts:
    """R-08: When code and keyword disagree, detect and flag the conflict."""

    def test_code_parking_keyword_scooter(self) -> None:
        result = classify_fine(
            _fields(
                violation_code="72",
                violation_reason="קורקינט על מדרכה",
            )
        )
        assert result.status == ClassificationStatus.AMBIGUOUS
        assert result.requires_confirmation is True
        assert result.fine_type == PARKING  # code wins but flagged

    def test_code_scooter_keyword_parking(self) -> None:
        result = classify_fine(
            _fields(
                violation_code="55",
                violation_reason="חנייה במקום אסור",
            )
        )
        assert result.status == ClassificationStatus.AMBIGUOUS
        assert result.fine_type == SCOOTER

    def test_matching_code_and_keyword_no_conflict(self) -> None:
        result = classify_fine(
            _fields(
                violation_code="72",
                violation_reason="חנייה במקום אסור",
            )
        )
        assert result.status == ClassificationStatus.CLASSIFIED
        assert len(result.conflicts) == 0


class TestClassifyEdgeCases:
    def test_missing_fields_dict(self) -> None:
        assert classify_fine({}).fine_type == UNKNOWN

    def test_field_with_none_value(self) -> None:
        fields = {"violation_code": {"value": None, "confidence": 0.0}}
        assert classify_fine(fields).fine_type == UNKNOWN

    def test_field_with_empty_string(self) -> None:
        fields = {"violation_code": {"value": "", "confidence": 0.5}}
        assert classify_fine(fields).fine_type == UNKNOWN


# ---------------------------------------------------------------------------
# APP-202: Authority normalization — Tel Aviv focus
# ---------------------------------------------------------------------------


class TestNormalizeAuthorityTelAviv:
    @pytest.mark.parametrize(
        "raw",
        [
            "עיריית תל אביב-יפו",
            "עיריית תל אביב",
            "תל אביב",
            "תל-אביב",
            "תל אביב יפו",
            'ת"א',
            "תא",
            "tel aviv",
            "Tel Aviv-Yafo",
            "tel-aviv-yafo",
            "tel aviv yafo",
            "TLV",
            "  תל אביב  ",
        ],
    )
    def test_tel_aviv_recognized(self, raw: str) -> None:
        assert normalize_authority(raw) == "tel_aviv"

    def test_tel_aviv_is_supported(self) -> None:
        support = AUTHORITY_SUPPORT.get("tel_aviv")
        assert support is not None
        assert support.supported is True
        assert "web" in support.channels


class TestNormalizeAuthorityFalsePositives:
    """R-09: Prevent false matches from substring matching."""

    def test_street_address_not_matched(self) -> None:
        assert normalize_authority("רחוב תל אביב 123") is None

    def test_partial_city_name_not_matched(self) -> None:
        assert normalize_authority("מחוז תל אביב הגדולה") is None


class TestNormalizeAuthorityOther:
    def test_jerusalem(self) -> None:
        assert normalize_authority("ירושלים") == "jerusalem"

    def test_haifa(self) -> None:
        assert normalize_authority("חיפה") == "haifa"

    def test_ramat_gan(self) -> None:
        assert normalize_authority("רמת גן") == "ramat_gan"

    def test_unknown_authority(self) -> None:
        assert normalize_authority("עיריית אשדוד") is None

    def test_none_input(self) -> None:
        assert normalize_authority(None) is None

    def test_empty_input(self) -> None:
        assert normalize_authority("") is None

    def test_unsupported_authority_identified(self) -> None:
        key = normalize_authority("ירושלים")
        assert key == "jerusalem"
        support = AUTHORITY_SUPPORT.get(key)
        assert support is not None
        assert support.supported is False


# ---------------------------------------------------------------------------
# Deadlines (R-01, R-02, R-10)
# ---------------------------------------------------------------------------


class TestDeadlines:
    def test_cancel_deadline_is_30_days(self) -> None:
        assert CANCEL_DEADLINE_DAYS == 30

    def test_trial_deadline_is_90_days(self) -> None:
        assert TRIAL_DEADLINE_DAYS == 90

    def test_both_procedures_returned(self) -> None:
        results = check_deadlines(
            violation_date=date(2026, 11, 1),
            receipt_date=date(2026, 11, 3),
            today=date(2026, 11, 10),
        )
        procedures = [r.procedure for r in results]
        assert "cancel" in procedures
        assert "trial" in procedures

    def test_cancel_deadline_from_receipt(self) -> None:
        results = check_deadlines(
            violation_date=date(2026, 11, 1),
            receipt_date=date(2026, 11, 5),
            today=date(2026, 11, 10),
        )
        cancel = next(r for r in results if r.procedure == "cancel")
        assert cancel.deadline == date(2026, 12, 5)
        assert "receipt_date" in cancel.basis

    def test_trial_deadline_from_receipt(self) -> None:
        results = check_deadlines(
            violation_date=date(2026, 11, 1),
            receipt_date=date(2026, 11, 5),
            today=date(2026, 11, 10),
        )
        trial = next(r for r in results if r.procedure == "trial")
        assert trial.deadline == date(2027, 2, 3)

    def test_fallback_to_violation_date(self) -> None:
        results = check_deadlines(
            violation_date=date(2026, 11, 1),
            receipt_date=None,
            today=date(2026, 11, 10),
        )
        cancel = next(r for r in results if r.procedure == "cancel")
        assert "violation_date" in cancel.basis
        assert "receipt_date" in cancel.missing

    def test_no_dates_returns_unknown(self) -> None:
        results = check_deadlines(violation_date=None, receipt_date=None, today=date(2026, 11, 10))
        assert all(r.status == "unknown" for r in results)

    def test_passed_cancel_ok_trial(self) -> None:
        results = check_deadlines(
            violation_date=None,
            receipt_date=date(2026, 10, 1),
            today=date(2026, 11, 10),
        )
        cancel = next(r for r in results if r.procedure == "cancel")
        trial = next(r for r in results if r.procedure == "trial")
        assert cancel.status == "passed"
        assert trial.status == "ok"

    def test_soon_status(self) -> None:
        results = check_deadlines(
            violation_date=None,
            receipt_date=date(2026, 10, 25),
            today=date(2026, 11, 15),
        )
        cancel = next(r for r in results if r.procedure == "cancel")
        assert cancel.status == "soon"


# ---------------------------------------------------------------------------
# Knowledge base rules
# ---------------------------------------------------------------------------


class TestKnowledgeBase:
    def test_tel_aviv_rules_loaded(self) -> None:
        from services.appeals_service.services.rules import load_rules

        rules = load_rules()
        assert "tlv-route" in rules
        assert "tlv-cancel-deadline" in rules
        assert "tlv-trial-deadline" in rules
        assert "tlv-fine-types" in rules
        assert "tlv-scooter" in rules

    def test_cancel_deadline_says_30_days(self) -> None:
        from services.appeals_service.services.rules import load_rules

        rule = load_rules()["tlv-cancel-deadline"]
        assert "30" in rule.text
        assert rule.source == "tel_aviv.md"

    def test_trial_deadline_says_90_days(self) -> None:
        from services.appeals_service.services.rules import load_rules

        rule = load_rules()["tlv-trial-deadline"]
        assert "90" in rule.text

    def test_route_mentions_form(self) -> None:
        from services.appeals_service.services.rules import load_rules

        rule = load_rules()["tlv-route"]
        assert "online" in rule.text.lower() or "form" in rule.text.lower()

    def test_fine_types_marked_unverified(self) -> None:
        from services.appeals_service.services.rules import load_rules

        rule = load_rules()["tlv-fine-types"]
        assert "UNVERIFIED" in rule.text

    def test_scooter_marked_unverified(self) -> None:
        from services.appeals_service.services.rules import load_rules

        rule = load_rules()["tlv-scooter"]
        assert "UNVERIFIED" in rule.text

    def test_bus_lane_rule_exists(self) -> None:
        from services.appeals_service.services.rules import load_rules

        assert "tlv-bus-lane" in load_rules()

    def test_payment_rule_exists(self) -> None:
        from services.appeals_service.services.rules import load_rules

        assert "tlv-payment" in load_rules()


# ---------------------------------------------------------------------------
# Legal source registry (R-07)
# ---------------------------------------------------------------------------


class TestLegalSources:
    def test_verified_sources_exist(self) -> None:
        verified = get_verified_sources("tel_aviv")
        assert len(verified) >= 2

    def test_unverified_sources_excluded(self) -> None:
        verified = get_verified_sources("tel_aviv")
        assert all(s.verification_status == VerificationStatus.VERIFIED for s in verified)

    def test_section72_is_unverified(self) -> None:
        assert not is_claim_verified("tlv-section72-codes")

    def test_scooter_codes_unverified(self) -> None:
        assert not is_claim_verified("tlv-scooter-codes")

    def test_cancel_page_verified(self) -> None:
        assert is_claim_verified("tlv-cancel-page-2026")

    def test_source_has_required_fields(self) -> None:
        src = LEGAL_SOURCES["tlv-cancel-page-2026"]
        assert src.authority == "tel_aviv"
        assert src.url.startswith("https://")
        assert src.retrieved_at is not None
        assert src.excerpt
