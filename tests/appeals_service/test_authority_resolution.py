"""APP-213: Tests for authority resolution (APP-208)."""

import pytest

from services.appeals_service.services.rules import (
    AuthorityMatch,
    normalize_authority,
    resolve_authority,
)


class TestExactMatches:
    def test_key_match(self) -> None:
        assert normalize_authority("tel_aviv") == "tel_aviv"

    def test_hebrew_name(self) -> None:
        assert normalize_authority("עיריית תל אביב-יפו") == "tel_aviv"

    def test_alias_hebrew_short(self) -> None:
        assert normalize_authority("תל אביב") == "tel_aviv"

    def test_alias_english(self) -> None:
        assert normalize_authority("tel aviv") == "tel_aviv"

    def test_alias_hyphenated(self) -> None:
        assert normalize_authority("tel-aviv") == "tel_aviv"

    def test_tlv_abbreviation(self) -> None:
        assert normalize_authority("tlv") == "tel_aviv"

    def test_hebrew_abbreviation(self) -> None:
        assert normalize_authority('ת"א') == "tel_aviv"


class TestUnicodeNormalization:
    def test_with_niqqud(self) -> None:
        # tel aviv with niqqud should still match
        assert normalize_authority("תֶּל אָבִיב") == "tel_aviv"

    def test_extra_whitespace(self) -> None:
        assert normalize_authority("  tel  aviv  ") == "tel_aviv"

    def test_mixed_case(self) -> None:
        assert normalize_authority("Tel Aviv") == "tel_aviv"

    def test_with_punctuation(self) -> None:
        assert normalize_authority('ת"א.') == "tel_aviv"


class TestFalsePositivePrevention:
    def test_partial_match_rejected(self) -> None:
        # "gan" alone should not match "ramat_gan"
        assert normalize_authority("גן") is None

    def test_substring_not_enough(self) -> None:
        # A word that happens to contain a city name as substring
        assert normalize_authority("הגנה") is None

    def test_unknown_authority(self) -> None:
        assert normalize_authority("עיריית אשדוד") is None


class TestPhraseContainment:
    def test_in_longer_text(self) -> None:
        assert normalize_authority("דוח מעיריית תל אביב") == "tel_aviv"

    def test_jerusalem(self) -> None:
        assert normalize_authority("ירושלים") == "jerusalem"

    def test_haifa(self) -> None:
        assert normalize_authority("חיפה") == "haifa"

    def test_ramat_gan(self) -> None:
        assert normalize_authority("רמת גן") == "ramat_gan"


class TestVerifiedProcedures:
    def test_tel_aviv_has_verified_procedures(self) -> None:
        result = resolve_authority("tel_aviv")
        assert result.has_verified_procedures is True

    def test_jerusalem_no_verified_procedures(self) -> None:
        result = resolve_authority("ירושלים")
        assert result.recognized is True
        assert result.has_verified_procedures is False

    def test_unknown_not_recognized(self) -> None:
        result = resolve_authority("עיריית אשדוד")
        assert result.recognized is False
        assert result.has_verified_procedures is False


class TestNoneAndEmpty:
    def test_none(self) -> None:
        assert normalize_authority(None) is None

    def test_empty_string(self) -> None:
        assert normalize_authority("") is None

    def test_whitespace_only(self) -> None:
        assert normalize_authority("   ") is None
