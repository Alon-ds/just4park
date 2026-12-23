"""Landmark list: fuzzy Hebrew/English matching and nearest lookup (no AWS)."""

from services.ai_service.voice.landmarks import (
    LANDMARKS,
    match_landmark,
    nearest_landmark,
    normalize_text,
    skeleton,
)


def test_match_exact_name():
    assert match_landmark("כיכר דיזנגוף").id == "dizengoff"


def test_match_defective_and_plene_spelling():
    assert match_landmark("כיכר דיזינגוף").id == "dizengoff"
    assert match_landmark("דיזנגוף").id == "dizengoff"


def test_match_hebrew_prefix():
    assert match_landmark("בשרונה").id == "sarona"
    assert match_landmark("לנמל יפו").id == "jaffa"


def test_match_english_alias():
    assert match_landmark("Dizengoff Square").id == "dizengoff"


def test_no_match():
    assert match_landmark("כיכר ציון") is None
    assert match_landmark("") is None


def test_nearest_landmark_within_radius():
    found = nearest_landmark(32.0761, 34.7711, 500)
    assert found is not None
    landmark, distance = found
    assert landmark.id == "dizengoff"
    assert 340 <= distance <= 400


def test_nearest_landmark_beyond_radius():
    assert nearest_landmark(32.0761, 34.7711, 200) is None


def test_skeleton_never_empty():
    assert skeleton("דיזינגוף") == skeleton("דיזנגוף")
    assert skeleton("וי") == "וי"
    assert skeleton("Park") == "Park"


def test_normalize_text():
    assert normalize_text('  כִּיכַּר   דיזנגוף!! "ג\'" ') == "כיכר דיזנגוף ג"
    assert len(LANDMARKS) > 0
