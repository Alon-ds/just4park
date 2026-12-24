"""Landmark list: fuzzy Hebrew/English matching and nearest lookup (no AWS)."""

import pytest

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


@pytest.mark.parametrize(
    "query",
    [
        *("שדרות", "בשדרות", "כיכר", "רחוב", "מרכז", "במרכז", "שוק", "לשוק"),
        *("קניון", "פארק", "חוף", "בית חולים", "Market", "Street"),
    ],
)
def test_generic_word_alone_is_not_a_landmark(query):
    assert match_landmark(query) is None


@pytest.mark.parametrize(
    ("query", "landmark_id"),
    [("הבימה", "habima"), ("הכרמל", "carmel"), ("דיזנגוף", "dizengoff"), ("Expo", "expo-tel-aviv")],
)
def test_distinctive_part_of_a_name_still_matches(query, landmark_id):
    assert match_landmark(query).id == landmark_id


@pytest.mark.parametrize("query", ["שדרות רוטשילד", "בגין", "יפו", "מבטחים", "המדינה"])
def test_other_parts_of_a_name_are_not_the_landmark(query):
    # "שדרות רוטשילד" used to be Rothschild 1; the boulevard is long, so it is searched.
    assert match_landmark(query) is None


@pytest.mark.parametrize("query", ["התחנה המרכזית תל אביב", "התחנה המרכזית", "התחנה הסופית"])
def test_common_noun_landmark_does_not_swallow_another_place(query):
    assert match_landmark(query) is None


@pytest.mark.parametrize("query", ["התחנה", "בהתחנה", "מתחם התחנה", "התחנה תל אביב", "The Station"])
def test_common_noun_landmark_still_matches_itself(query):
    assert match_landmark(query).id == "hatachana"


@pytest.mark.parametrize(
    "query",
    ["גורדון 12 תל אביב", "גורדון 12א", "לוינסקי 40", "בלוינסקי 40", "הברזל 5", "רוטשילד 1א"],
)
def test_numbered_address_is_not_the_landmark_on_that_street(query):
    assert match_landmark(query) is None


@pytest.mark.parametrize(
    ("query", "landmark_id"),
    [
        ("רוטשילד 1", "rothschild-1"),
        ("ברוטשילד 1 תל אביב", "rothschild-1"),
        ("גורדון", "gordon-beach"),
        ("הברזל 20", "barzel-20"),
    ],
)
def test_landmark_with_its_own_number_still_matches(query, landmark_id):
    assert match_landmark(query).id == landmark_id
