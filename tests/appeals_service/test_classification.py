"""Tests for fine classification (APP-201) and authority normalization (APP-202)."""

import pytest

from services.appeals_service.services.classification import (
    MUNICIPAL_ENFORCEMENT,
    PARKING,
    SCOOTER,
    UNKNOWN,
    UNSUPPORTED,
    classify_fine,
)
from services.appeals_service.services.rules import (
    AUTHORITY_SUPPORT,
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
        assert result.confidence >= 0.9

    def test_parking_code_72b(self) -> None:
        assert classify_fine(_fields(violation_code="72(ב)")).fine_type == PARKING

    def test_parking_code_72_plain(self) -> None:
        assert classify_fine(_fields(violation_code="72")).fine_type == PARKING

    def test_scooter_code_55(self) -> None:
        result = classify_fine(_fields(violation_code="55(ב)"))
        assert result.fine_type == SCOOTER
        assert result.confidence >= 0.9

    def test_scooter_code_56(self) -> None:
        assert classify_fine(_fields(violation_code="56")).fine_type == SCOOTER

    def test_municipal_code_228(self) -> None:
        result = classify_fine(_fields(violation_code="228"))
        assert result.fine_type == MUNICIPAL_ENFORCEMENT

    def test_unrecognized_code(self) -> None:
        result = classify_fine(_fields(violation_code="999"))
        assert result.fine_type == UNSUPPORTED
        assert result.confidence < 0.9

    def test_empty_code_no_reason(self) -> None:
        result = classify_fine(_fields(violation_code=None, violation_reason=None))
        assert result.fine_type == UNKNOWN
        assert result.confidence == 0.0


class TestClassifyByReason:
    def test_parking_keyword_hebrew(self) -> None:
        result = classify_fine(_fields(violation_code=None, violation_reason="חנייה במקום אסור"))
        assert result.fine_type == PARKING

    def test_scooter_keyword(self) -> None:
        result = classify_fine(
            _fields(violation_code=None, violation_reason="נסיעה על מדרכה בקורקינט")
        )
        assert result.fine_type == SCOOTER

    def test_municipal_keyword(self) -> None:
        result = classify_fine(_fields(violation_code=None, violation_reason="פסולת בנייה"))
        assert result.fine_type == MUNICIPAL_ENFORCEMENT

    def test_code_takes_precedence_over_reason(self) -> None:
        result = classify_fine(_fields(violation_code="72(א)", violation_reason="נסיעה בקורקינט"))
        assert result.fine_type == PARKING

    def test_no_evidence(self) -> None:
        result = classify_fine(_fields())
        assert result.fine_type == UNKNOWN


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
# APP-203: Knowledge base rules loaded
# ---------------------------------------------------------------------------


class TestKnowledgeBase:
    def test_tel_aviv_rules_loaded(self) -> None:
        from services.appeals_service.services.rules import load_rules

        rules = load_rules()
        assert "tlv-route" in rules
        assert "tlv-deadline" in rules
        assert "tlv-fine-types" in rules
        assert "tlv-scooter" in rules

    def test_tel_aviv_deadline_rule_content(self) -> None:
        from services.appeals_service.services.rules import load_rules

        rule = load_rules()["tlv-deadline"]
        assert "90" in rule.text
        assert rule.source == "tel_aviv.md"

    def test_tel_aviv_route_mentions_online(self) -> None:
        from services.appeals_service.services.rules import load_rules

        rule = load_rules()["tlv-route"]
        assert "online" in rule.text.lower() or "form" in rule.text.lower()
