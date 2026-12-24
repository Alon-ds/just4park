"""Destination resolution rules, fed with captured Amazon Location responses (no AWS)."""

import asyncio
import json
from pathlib import Path

import pytest

from services.ai_service.voice.places_client import PlaceCandidate, PlaceSearchError
from services.ai_service.voice.resolve import ResolveConfig, resolve_destination

FIXTURES = json.loads(
    (Path(__file__).parent / "fixtures" / "location_places_samples.json").read_text(
        encoding="utf-8"
    )
)
CENTER_LAT, CENTER_LON = 32.0780, 34.7740
METERS_PER_DEGREE_LAT = 111_195


def fixture_candidates(query: str) -> list[PlaceCandidate]:
    return [
        PlaceCandidate(
            title=item["Title"],
            label=item["Address"]["Label"],
            place_type=item["PlaceType"],
            lat=item["Position"][1],
            lon=item["Position"][0],
        )
        for item in FIXTURES[query]
    ]


def place(label: str, lat: float, lon: float = 34.80, place_type: str = "Street") -> PlaceCandidate:
    return PlaceCandidate(title="raw title", label=label, place_type=place_type, lat=lat, lon=lon)


def north_of(lat: float, meters: float) -> float:
    return lat + meters / METERS_PER_DEGREE_LAT


def config(snap_radius_m: int = 500) -> ResolveConfig:
    return ResolveConfig(
        snap_radius_m=snap_radius_m,
        center_lat=CENTER_LAT,
        center_lon=CENTER_LON,
        service_radius_m=25_000,
    )


class FakeSearcher:
    def __init__(self, candidates=(), error: Exception | None = None):
        self.calls: list[tuple[str, float, float]] = []
        self._candidates = list(candidates)
        self._error = error

    async def search(self, text, bias_lat, bias_lon, max_results=5):
        self.calls.append((text, bias_lat, bias_lon))
        if self._error:
            raise self._error
        return self._candidates


async def test_landmark_name_skips_search():
    searcher = FakeSearcher()
    result = await resolve_destination("כיכר דיזינגוף", searcher, config())
    assert (result.status, result.source, result.confidence) == ("resolved", "landmark", "high")
    assert result.label == "כיכר דיזנגוף"
    assert (result.latitude, result.longitude) == (32.0777, 34.7745)
    assert searcher.calls == []


async def test_street_snaps_to_nearby_landmark():
    searcher = FakeSearcher(fixture_candidates("רחוב בוגרשוב"))
    result = await resolve_destination("רחוב בוגרשוב", searcher, config(500))
    assert searcher.calls == [("רחוב בוגרשוב", CENTER_LAT, CENTER_LON)]
    assert (result.status, result.source) == ("resolved", "snapped")
    assert result.label == "כיכר דיזנגוף"
    assert (result.latitude, result.longitude) == (32.0777, 34.7745)
    assert result.spoken_as.startswith("רחוב בוגרשוב")
    assert 300 <= result.distance_to_landmark_m <= 400


async def test_street_beyond_snap_radius_is_geocoded():
    searcher = FakeSearcher(fixture_candidates("רחוב בוגרשוב"))
    result = await resolve_destination("רחוב בוגרשוב", searcher, config(200))
    assert (result.status, result.source) == ("resolved", "geocoded")
    assert result.label == "רחוב בוגרשוב"
    assert (result.latitude, result.longitude) == (32.0761, 34.77109)
    assert result.spoken_as is None
    assert result.distance_to_landmark_m is None


@pytest.mark.parametrize(
    ("place_type", "confidence"),
    [("PointAddress", "high"), ("Street", "high"), ("PointOfInterest", "medium")],
)
async def test_geocoded_confidence_follows_place_type(place_type, confidence):
    searcher = FakeSearcher([place("בוגרשוב, תל אביב", 32.0761, place_type=place_type)])
    result = await resolve_destination("רחוב בוגרשוב", searcher, config(0))
    assert (result.source, result.confidence) == ("geocoded", confidence)


@pytest.mark.parametrize(
    ("query", "index", "label"),
    [("רוטשילד 10 תל אביב", 2, "שדרות רוטשילד 10"), ("הרצל 5 תל אביב", 1, "הרצל 5")],
)
async def test_exact_address_is_never_snapped(query, index, label):
    # Both are within 500 m of the "Rothschild 1" landmark.
    expected = fixture_candidates(query)[index]
    result = await resolve_destination(query, FakeSearcher(fixture_candidates(query)), config(500))
    assert (result.status, result.source, result.confidence) == ("resolved", "geocoded", "high")
    assert (result.latitude, result.longitude) == (expected.lat, expected.lon)
    assert result.label == label
    assert result.spoken_as is None


async def test_city_in_query_beats_amazon_order():
    candidates = fixture_candidates("רוטשילד 10 תל אביב")
    assert "בת ים" in candidates[0].label
    # Snapping is off: this address is about 130 m from the "Rothschild 1" landmark.
    result = await resolve_destination("רוטשילד 10 תל אביב", FakeSearcher(candidates), config(0))
    assert result.status == "resolved"
    assert "תל אביב" in candidates[2].label
    assert (result.latitude, result.longitude) == (candidates[2].lat, candidates[2].lon)
    assert result.label == "שדרות רוטשילד 10"


async def test_city_in_query_settles_same_named_streets():
    # Ramat Gan first, then Tel Aviv; both shorten to the same label, 4 km apart.
    candidates = fixture_candidates("הרצל 5 תל אביב")
    result = await resolve_destination("הרצל 5 תל אביב", FakeSearcher(candidates), config(0))
    assert result.status == "resolved"
    assert (result.latitude, result.longitude) == (candidates[1].lat, candidates[1].lon)


async def test_raw_title_never_used_as_label(monkeypatch):
    monkeypatch.setattr("services.ai_service.voice.resolve.match_landmark", lambda text: None)
    candidates = fixture_candidates("כיכר דיזנגוף")
    assert "זנגף שתפת" in candidates[0].title
    assert "זנגף שתפת" in candidates[0].label
    result = await resolve_destination("כיכר דיזנגוף", FakeSearcher(candidates), config(0))
    assert result.label == "כיכר דיזנגוף"
    assert (result.latitude, result.longitude) == (32.07805, 34.77376)


async def test_label_without_query_token_ranks_last():
    searcher = FakeSearcher([place("זנגף שתפת, חיפה", 32.05), place("בוגרשוב, תל אביב", 32.06)])
    result = await resolve_destination("רחוב בוגרשוב", searcher, config(0))
    assert result.label == "בוגרשוב"
    assert result.confidence == "high"


@pytest.mark.parametrize(("snap_radius_m", "source"), [(0, "geocoded"), (500, "snapped")])
async def test_only_candidate_without_overlap_is_low_confidence(snap_radius_m, source):
    searcher = FakeSearcher([place("זנגף שתפת, חיפה", 32.0761, 34.77109)])
    result = await resolve_destination("רחוב בוגרשוב", searcher, config(snap_radius_m))
    assert (result.status, result.source, result.confidence) == ("resolved", source, "low")


async def test_two_same_name_places_far_apart_resolve_to_the_one_nearest_the_center():
    lats = [32.03, north_of(32.03, 600)]
    searcher = FakeSearcher([place("הרצל 5, חולון", lats[0]), place("הרצל 5, רמת גן", lats[1])])
    result = await resolve_destination("הרצל 5", searcher, config(0))
    assert (result.status, result.latitude, result.confidence) == ("resolved", lats[1], "low")
    # The other one is offered after the search, without holding it up.
    assert [c.label for c in result.candidates] == ["הרצל 5, חולון"]
    assert not result.confirm_recommended


async def test_same_name_twice_in_the_named_city_is_the_one_nearest_the_center():
    lats = [32.08, north_of(32.08, 600)]
    searcher = FakeSearcher(
        [
            place("הרצל 5, 5245230 רמת גן, ישראל", lats[1]),
            place("הרצל 5, 5245229 רמת גן, ישראל", lats[0]),
        ]
    )
    result = await resolve_destination("הרצל 5 רמת גן", searcher, config(0))
    assert (result.status, result.label, result.latitude) == ("resolved", "הרצל 5, רמת גן", 32.08)
    assert [(c.label, c.latitude) for c in result.candidates] == [("הרצל 5, רמת גן", lats[1])]
    assert (result.confidence, result.confirm_recommended) == ("low", False)


async def test_other_places_are_listed_once_nearest_first_and_at_most_two():
    offsets = [0, 600, 650, 1200, 1800]
    searcher = FakeSearcher([place(f"הרצל, חולון {m}", north_of(32.01, m)) for m in offsets])
    result = await resolve_destination("הרצל חולון", searcher, config(0))
    assert result.latitude == north_of(32.01, 1800)
    assert [c.latitude for c in result.candidates] == [north_of(32.01, m) for m in (1200, 650)]


async def test_two_same_name_places_close_are_one_place():
    searcher = FakeSearcher([place("הרצל 5, א", 32.03), place("הרצל 5, ב", north_of(32.03, 80))])
    result = await resolve_destination("הרצל 5", searcher, config())
    assert result.status == "resolved"
    assert result.latitude == 32.03
    assert result.candidates == []


async def test_same_name_place_outside_area_is_not_ambiguous():
    searcher = FakeSearcher([place("הרצל 5, א", 32.03), place("הרצל 5, אילת", 29.5577, 34.9519)])
    result = await resolve_destination("הרצל 5", searcher, config())
    assert result.status == "resolved"


async def test_out_of_area():
    searcher = FakeSearcher([place("אילת, ישראל", 29.5577, 34.9519, "Locality")])
    result = await resolve_destination("אילת", searcher, config())
    assert (result.status, result.label) == ("out_of_area", "אילת")
    assert result.latitude is None
    assert result.source is None


async def test_no_results():
    result = await resolve_destination("רחוב בוגרשוב", FakeSearcher(), config())
    assert result.status == "not_found"
    assert result.label is None
    assert result.candidates == []


async def test_candidate_without_label_never_falls_back_to_title():
    result = await resolve_destination("רחוב בוגרשוב", FakeSearcher([place("", 32.05)]), config())
    assert result.status == "not_found"


async def test_searcher_error_propagates():
    searcher = FakeSearcher(error=PlaceSearchError("place search failed"))
    with pytest.raises(PlaceSearchError):
        await resolve_destination("רחוב בוגרשוב", searcher, config())


async def test_search_results_are_not_mutated():
    candidates = fixture_candidates("רוטשילד 10 תל אביב")
    searcher = FakeSearcher(candidates)
    await resolve_destination("רוטשילד 10 תל אביב", searcher, config())
    assert searcher._candidates == candidates


async def test_generic_street_word_is_not_evidence():
    searcher = FakeSearcher(
        [
            place("בן יהודה, תל אביב - יפו", 32.08),
            place("רחוב יהודה הלוי, תל אביב - יפו", 32.06),
        ]
    )
    result = await resolve_destination("רחוב בן יהודה", searcher, config(0))
    assert (result.label, result.latitude, result.confidence) == ("בן יהודה", 32.08, "high")


@pytest.mark.parametrize("query", ["רחוב בוגרשוב", "ברחוב בוגרשוב"])
async def test_only_generic_word_in_common_is_low_confidence(query):
    searcher = FakeSearcher([place("רחוב הרצל, חולון", 32.02)])
    result = await resolve_destination(query, searcher, config(0))
    assert (result.status, result.label, result.confidence) == (
        "resolved",
        "רחוב הרצל, חולון",
        "low",
    )


async def test_street_name_beats_city_name():
    searcher = FakeSearcher(
        [
            place("הרצל 3, תל אביב", 32.063, 34.770, "PointAddress"),
            place("רוטשילד 10, בת ים", 32.02649, 34.74354, "PointAddress"),
        ]
    )
    result = await resolve_destination("רוטשילד 10 תל אביב", searcher, config())
    assert (result.label, result.latitude) == ("רוטשילד 10, בת ים", 32.02649)


async def test_house_number_must_match_exactly():
    searcher = FakeSearcher([place("הרצל 15, תל אביב", 32.05), place("הרצל 5, תל אביב", 32.06)])
    result = await resolve_destination("הרצל 5", searcher, config(0))
    assert (result.status, result.label) == ("resolved", "הרצל 5")


async def test_attached_prefix_still_matches_the_street():
    searcher = FakeSearcher([place("הרצל, תל אביב", 32.05), place("בוגרשוב, תל אביב", 32.0761)])
    result = await resolve_destination("לבוגרשוב", searcher, config(0))
    assert (result.label, result.confidence) == ("בוגרשוב", "high")


async def test_places_without_overlap_are_never_ambiguous():
    searcher = FakeSearcher([place("הרצל, חולון", 32.02), place("הרצל, רמת גן", 32.08)])
    result = await resolve_destination("רחוב בוגרשוב", searcher, config(0))
    assert (result.status, result.latitude, result.confidence) == ("resolved", 32.02, "low")


async def test_in_area_place_wins_a_tie():
    searcher = FakeSearcher(
        [place("הרצל 5, אילת", 29.5577, 34.9519), place("הרצל 5, חולון", 32.02)]
    )
    result = await resolve_destination("הרצל 5", searcher, config(0))
    assert (result.status, result.latitude) == ("resolved", 32.02)


async def test_named_far_city_is_still_out_of_area():
    searcher = FakeSearcher(
        [place("הרצל 5, חולון", 32.02), place("הרצל 5, אילת", 29.5577, 34.9519)]
    )
    result = await resolve_destination("הרצל 5 אילת", searcher, config(0))
    assert result.status == "out_of_area"


async def test_identical_full_labels_are_one_place():
    label = "הרצל 5, 5245229 רמת גן, ישראל"
    searcher = FakeSearcher([place(label, 32.03), place(label, north_of(32.03, 600))])
    result = await resolve_destination("הרצל 5", searcher, config(0))
    assert (result.status, result.latitude) == ("resolved", 32.03)
    assert result.candidates == []


async def test_house_number_alone_is_not_evidence():
    wrong = place("הרצל 10, תל אביב - יפו", 32.063)
    result = await resolve_destination("רוטשילד 10", FakeSearcher([wrong]), config(0))
    assert (result.status, result.label, result.confidence) == (
        "resolved",
        "הרצל 10, תל אביב - יפו",
        "low",
    )

    right = place("רוטשילד, תל אביב - יפו", 32.0645)
    result = await resolve_destination("רוטשילד 10", FakeSearcher([wrong, right]), config(0))
    assert (result.label, result.latitude, result.confidence) == (
        "רוטשילד, תל אביב - יפו",
        32.0645,
        "low",
    )


async def test_named_city_beats_house_number():
    searcher = FakeSearcher([place("הרצל 5, חולון", 32.02), place("הרצל 7, תל אביב - יפו", 32.063)])
    result = await resolve_destination("הרצל 5 תל אביב", searcher, config(0))
    assert (result.label, result.latitude) == ("הרצל 7, תל אביב - יפו", 32.063)


async def test_prefix_on_a_short_city_word_keeps_confidence():
    candidates = fixture_candidates("רוטשילד 10 תל אביב")
    result = await resolve_destination("רוטשילד 10 בתל אביב", FakeSearcher(candidates), config())
    assert (result.latitude, result.confidence) == (candidates[2].lat, "high")


@pytest.mark.parametrize("query", ["ברק", "בברק", "הברק", "וברק", "שברק", "מברק", "לברק"])
async def test_word_matches_as_said_or_without_its_prefix(query):
    result = await resolve_destination(
        query, FakeSearcher([place("ברק, תל אביב", 32.06)]), config(0)
    )
    assert (result.label, result.confidence) == ("ברק", "high")


async def test_partly_matching_street_name_is_low_confidence():
    wrong = place("בן גוריון, תל אביב - יפו", 32.083)
    result = await resolve_destination("רחוב בן יהודה", FakeSearcher([wrong]), config(0))
    assert (result.status, result.label, result.confidence) == (
        "resolved",
        "בן גוריון, תל אביב - יפו",
        "low",
    )

    right = place("בן יהודה, תל אביב - יפו", 32.08)
    result = await resolve_destination("רחוב בן יהודה", FakeSearcher([wrong, right]), config(0))
    assert (result.label, result.latitude, result.confidence) == ("בן יהודה", 32.08, "high")


async def test_address_in_another_city_than_named_is_low_confidence():
    bat_yam, _, tel_aviv = fixture_candidates("רוטשילד 10 תל אביב")
    result = await resolve_destination("רוטשילד 10 תל אביב", FakeSearcher([bat_yam]), config())
    assert (result.latitude, result.confidence) == (bat_yam.lat, "low")

    result = await resolve_destination("רוטשילד 10 תל אביב", FakeSearcher([tel_aviv]), config())
    assert (result.latitude, result.confidence) == (tel_aviv.lat, "high")


async def test_stripped_prefix_is_compared_literally():
    # Without its first letter "בגין" is "גין", whose skeleton equals the word "גן".
    garden = place("גן העיר, תל אביב - יפו", 32.0815)
    begin_road = place("דרך מנחם בגין, תל אביב - יפו", 32.07)
    result = await resolve_destination("דרך בגין", FakeSearcher([garden, begin_road]), config(0))
    assert (result.label, result.confidence) == ("דרך מנחם בגין", "high")

    result = await resolve_destination("דרך בגין", FakeSearcher([garden]), config(0))
    assert (result.label, result.confidence) == ("גן העיר, תל אביב - יפו", "low")


@pytest.mark.parametrize(
    ("query", "stripped", "as_said"),
    [
        ("ברק", "רק, חולון", "ברק, חולון"),
        ("הרצל ברק", "הרצל, רק", "הרצל, ברק"),
    ],
)
async def test_word_as_said_breaks_a_tie_with_its_stripped_form(query, stripped, as_said):
    searcher = FakeSearcher([place(stripped, 32.02), place(as_said, 32.06)])
    result = await resolve_destination(query, searcher, config(0))
    assert (result.status, result.latitude) == ("resolved", 32.06)


@pytest.mark.parametrize("place_type", ["Street", "PointAddress", "PointOfInterest"])
async def test_missing_house_number_is_a_guess(place_type):
    searcher = FakeSearcher([place("הרצל 7, תל אביב - יפו", 32.063, place_type=place_type)])
    result = await resolve_destination("הרצל 5 תל אביב", searcher, config(0))
    assert (result.label, result.confidence) == ("הרצל 7, תל אביב - יפו", "low")


async def test_house_number_outside_the_place_name_does_not_count():
    searcher = FakeSearcher([place("הרצל, כניסה 5, תל אביב - יפו", 32.063)])
    result = await resolve_destination("הרצל 5 תל אביב", searcher, config(0))
    assert result.confidence == "low"


async def test_street_with_a_prefix_beats_the_bare_city():
    searcher = FakeSearcher(
        [place("חולון, ישראל", 32.02, place_type="Locality"), place("הרצל, חולון, ישראל", 32.03)]
    )
    result = await resolve_destination("בהרצל חולון", searcher, config(0))
    assert (result.label, result.latitude, result.confidence) == ("הרצל", 32.03, "high")


async def test_in_area_outranks_a_word_as_said():
    searcher = FakeSearcher([place("ברק, אילת", 29.5577, 34.9519), place("רק, חולון", 32.02)])
    result = await resolve_destination("ברק", searcher, config(0))
    assert (result.status, result.latitude) == ("resolved", 32.02)


async def test_long_word_matches_with_both_a_prefix_and_a_spelling_variant():
    searcher = FakeSearcher([place("דיזנגוף 50, תל אביב - יפו", 32.0761)])
    result = await resolve_destination("בדיזינגוף 50", searcher, config(0))
    assert (result.label, result.confidence) == ("דיזנגוף 50", "high")


@pytest.mark.parametrize(
    ("query", "right", "wrong"),
    [
        (
            "הרצל 5 תל אביב",
            ("הרצל 5, תל אביב - יפו, ישראל", "PointAddress"),
            ("תל אביב - יפו, ישראל", "Locality"),
        ),
        (
            "הרצל 5 תל אביב",
            ("הרצל 5, תל אביב - יפו, ישראל", "PointAddress"),
            ("מוזיאון תל אביב לאמנות, שאול המלך 27, תל אביב - יפו", "PointOfInterest"),
        ),
        ("ביאליק רמת גן", ("ביאליק, רמת גן", "Street"), ("רמת גן, ישראל", "Locality")),
        (
            "Herzl Street Tel Aviv",
            ("Herzl Street, Tel Aviv-Yafo", "Street"),
            ("Tel Aviv-Yafo, Israel", "Locality"),
        ),
    ],
)
@pytest.mark.parametrize("right_first", [True, False])
async def test_complete_street_beats_a_two_word_city(query, right, wrong, right_first):
    places = [
        place(right[0], 32.063, place_type=right[1]),
        place(wrong[0], 32.08, place_type=wrong[1]),
    ]
    searcher = FakeSearcher(places if right_first else places[::-1])
    result = await resolve_destination(query, searcher, config(0))
    assert (result.status, result.latitude, result.confidence) == ("resolved", 32.063, "high")


async def test_house_number_with_a_letter_is_a_number():
    searcher = FakeSearcher([place("הרצל 12, תל אביב", 32.063, place_type="PointAddress")])
    result = await resolve_destination("הרצל 12א", searcher, config(0))
    # The entrance is not in the data, but it is the same building.
    assert (result.label, result.confidence) == ("הרצל 12", "medium")


@pytest.mark.parametrize(
    ("query", "wrong", "right"),
    [
        ("רוטשילד 12א", "הרצל 12א, תל אביב", "רוטשילד, תל אביב"),
        ("Bialik 5b", "Herzl 5B, Holon", "Bialik, Tel Aviv"),
    ],
)
async def test_house_number_with_a_letter_is_not_street_evidence(query, wrong, right):
    searcher = FakeSearcher([place(wrong, 32.063), place(right, 32.0645)])
    result = await resolve_destination(query, searcher, config(0))
    assert (result.latitude, result.confidence) == (32.0645, "low")


async def test_far_same_name_place_counts_even_when_the_runner_up_is_close():
    lats = [32.03, north_of(32.03, 80), north_of(32.03, 3000)]
    cities = ["חולון", "בת ים", "רמת גן"]
    searcher = FakeSearcher(
        [place(f"הרצל 5, {c}", lat) for c, lat in zip(cities, lats, strict=True)]
    )
    result = await resolve_destination("הרצל 5", searcher, config(0))
    assert (result.status, result.latitude, result.confidence) == ("resolved", lats[2], "low")


async def test_far_same_name_place_counts_past_a_differently_named_one():
    searcher = FakeSearcher(
        [
            place("הרצל, חולון", 32.02),
            place("מלון הרצל, חולון", 32.021),
            place("הרצל, רמת גן", 32.08),
        ]
    )
    result = await resolve_destination("הרצל", searcher, config(0))
    assert (result.status, result.latitude, result.confidence) == ("resolved", 32.08, "low")


class ScriptedSearcher:
    """Answers each query text with its own candidates."""

    def __init__(self, answers: dict[str, list[PlaceCandidate]]):
        self.calls: list[str] = []
        self._answers = answers

    async def search(self, text, bias_lat, bias_lon, max_results=5):
        self.calls.append(text)
        return self._answers.get(text, [])


# From the live gold run of 2026-12-23: Amazon lists nearby streets named after far cities.
JERUSALEM = place("ירושלים, ישראל", 31.78011, 35.21846, "Locality")
JERUSALEM_STREET = place("ירושלים, בת ים, ישראל", 32.02584, 34.75117)
EILAT = place("אילת, דרום, ישראל", 29.55002, 34.95305, "Locality")
EILAT_STREETS = [
    place("אילת, תל אביב - יפו, ישראל", 32.05775, 34.76352),
    place("אילת, גבעתיים, ישראל", 32.06776, 34.80627),
]


@pytest.mark.parametrize(
    ("query", "places"),
    [
        ("ירושלים", [JERUSALEM, JERUSALEM_STREET]),
        ("בירושלים", [JERUSALEM_STREET, JERUSALEM]),
        ("אילת", [*EILAT_STREETS, EILAT]),
    ],
)
async def test_bare_city_name_means_the_city_not_a_street(query, places):
    result = await resolve_destination(query, FakeSearcher(places), config())
    assert (result.status, result.latitude, result.candidates) == ("out_of_area", None, [])


async def test_street_named_after_a_city_is_still_reachable():
    searcher = FakeSearcher([JERUSALEM, JERUSALEM_STREET])
    result = await resolve_destination("רחוב ירושלים", searcher, config(0))
    assert (result.status, result.latitude) == ("resolved", 32.02584)


@pytest.mark.parametrize(
    ("query", "label", "lat", "lon"),
    [
        ("דיזנגוף סנטר", "דיזנגוף סנטר, מאיר דיזנגוף 50, תל אביב - יפו", 32.07514, 34.77571),
        (
            "מוזיאון תל אביב לאמנות",
            "מוזיאון תל אביב לאמנות, שדרות שאול המלך 27, תל אביב - יפו",
            32.07736,
            34.78675,
        ),
    ],
)
async def test_place_found_by_its_own_name_is_not_snapped(query, label, lat, lon):
    searcher = FakeSearcher([place(label, lat, lon, "PointOfInterest")])
    result = await resolve_destination(query, searcher, config(500))
    assert (result.source, result.label, result.latitude) == ("geocoded", query, lat)


async def test_poorly_matching_place_is_still_snapped():
    shop = place("חנות אחרת, תל אביב - יפו", 32.07514, 34.77571, "PointOfInterest")
    result = await resolve_destination("דיזנגוף סנטר", FakeSearcher([shop]), config(500))
    assert (result.source, result.confidence) == ("snapped", "low")


FAR_STREET = place("אבן גבירול, ראשון לציון, ישראל", 31.97646, 34.77598)
HOME_STREET = place("אבן גבירול, תל אביב - יפו, ישראל", 32.0865, 34.7820)


async def test_street_missing_from_the_home_city_is_searched_there():
    searcher = ScriptedSearcher(
        {"רחוב אבן גבירול": [FAR_STREET], "אבן גבירול תל אביב - יפו": [HOME_STREET]}
    )
    result = await resolve_destination("רחוב אבן גבירול", searcher, config(0))
    assert searcher.calls == ["רחוב אבן גבירול", "אבן גבירול תל אביב - יפו"]
    # Low: the same street in Rishon LeZion is in the area too, so the client asks.
    assert (result.status, result.latitude, result.confidence) == ("resolved", 32.0865, "low")


async def test_unrelated_result_triggers_a_home_city_search():
    garbled = place("ת תל אבב מגל נה, אילת 61, תל אביב - יפו", 32.05945, 34.76733)
    home = place("פלורנטין, תל אביב - יפו", 32.0563, 34.7700)
    searcher = ScriptedSearcher({"רחוב פלורנטין": [garbled], "פלורנטין תל אביב - יפו": [home]})
    result = await resolve_destination("רחוב פלורנטין", searcher, config(0))
    assert (result.label, result.confidence) == ("פלורנטין", "high")


@pytest.mark.parametrize(
    "second",
    [
        [],
        [place("תל אביב - יפו, ישראל", 32.08, place_type="Locality")],
        [place("אבן גבירול, חולון", 32.02)],
    ],
)
async def test_home_city_search_without_a_full_match_keeps_the_first_answer(second):
    searcher = ScriptedSearcher(
        {"רחוב אבן גבירול": [FAR_STREET], "אבן גבירול תל אביב - יפו": second}
    )
    result = await resolve_destination("רחוב אבן גבירול", searcher, config(0))
    assert (result.status, result.latitude) == ("resolved", 31.97646)


@pytest.mark.parametrize(
    ("query", "places"),
    [
        ("אבן גבירול ראשון לציון", [FAR_STREET]),
        ("אבן גבירול תל אביב - יפו", [FAR_STREET]),
        ("אבן גבירול", [HOME_STREET]),
        ("אילת", [EILAT]),
        ("הכותל המערבי", [place("הכותל המערבי, ירושלים", 31.7767, 35.2345, "PointOfInterest")]),
        ("גלגבלוש פרנטיקס", []),
    ],
)
async def test_no_second_search_when_the_first_one_settles_it(query, places):
    searcher = ScriptedSearcher({query: places})
    await resolve_destination(query, searcher, config(0))
    assert searcher.calls == [query]


@pytest.mark.parametrize("query", ["רחוב פלורנטין", "ברחוב פלורנטין", "פלורנטין"])
async def test_home_city_search_leaves_out_the_word_street(query):
    # Live, "רחוב פלורנטין" and "רחוב פלורנטין תל אביב" both returned one garbled shop.
    garbled = place("ת תל אבב מגל נה, אילת 61, תל אביב - יפו", 32.05945, 34.76733)
    searcher = ScriptedSearcher({query: [garbled]})
    await resolve_destination(query, searcher, config(0))
    assert searcher.calls == [query, "פלורנטין תל אביב - יפו"]


async def test_neighbourhood_found_by_name_is_not_snapped():
    # Live: Florentin was moved 463 m to the Levinsky market.
    florentin = place("פלורנטין, תל אביב - יפו, תל אביב, ישראל", 32.05721, 34.76897, "District")
    result = await resolve_destination("פלורנטין", FakeSearcher([florentin]), config(500))
    assert (result.source, result.label, result.latitude) == ("geocoded", "פלורנטין", 32.05721)


async def test_word_found_only_in_the_address_does_not_stop_the_home_city_search():
    # Live: a charity whose name holds the word "street" was the only result.
    charity = place(
        "אד ר - ארגון דרי רחוב, ארלוזורוב 200, תל אביב - יפו", 32.08247, 34.79425, "PointOfInterest"
    )
    street = place("ארלוזורוב, תל אביב - יפו", 32.08769, 34.77118)
    searcher = ScriptedSearcher({"רחוב ארלוזורוב": [charity], "ארלוזורוב תל אביב - יפו": [street]})
    result = await resolve_destination("רחוב ארלוזורוב", searcher, config(0))
    assert (result.label, result.latitude, result.confidence) == ("ארלוזורוב", 32.08769, "high")


HERZL_5 = [
    place("הרצל 5, 5245229 רמת גן, ישראל", 32.08053, 34.81925, "PointAddress"),
    place("הרצל 5, חולון, ישראל", 32.02, 34.775, "PointAddress"),
    place("הרצל 5, 6688216 תל אביב - יפו, ישראל", 32.06315, 34.77002, "PointAddress"),
]


@pytest.mark.parametrize(("query", "confidence"), [("הרצל 5", "low"), ("הרצל 5 תל אביב", "high")])
@pytest.mark.parametrize("snap_radius_m", [0, 500])
async def test_address_in_several_cities_means_the_central_one(query, confidence, snap_radius_m):
    result = await resolve_destination(query, FakeSearcher(HERZL_5), config(snap_radius_m))
    # The client asks about a guess, so its label says which city.
    label = "הרצל 5, תל אביב - יפו" if confidence == "low" else "הרצל 5"
    assert (result.status, result.label, result.latitude) == ("resolved", label, 32.06315)
    assert (result.source, result.confidence) == ("geocoded", confidence)


@pytest.mark.parametrize("tel_aviv_first", [True, False])
async def test_street_word_in_one_label_does_not_hide_the_same_address(tel_aviv_first):
    tel_aviv = place("שדרות רוטשילד 10, תל אביב - יפו", 32.06273, 34.77022, "PointAddress")
    bat_yam = place("רוטשילד 10, בת ים", 32.02649, 34.74354, "PointAddress")
    places = [tel_aviv, bat_yam] if tel_aviv_first else [bat_yam, tel_aviv]
    result = await resolve_destination("רוטשילד 10", FakeSearcher(places), config())
    assert (result.status, result.latitude, result.confidence) == ("resolved", 32.06273, "low")


async def test_address_seen_only_in_the_first_search_still_lowers_confidence():
    # Live: "רחוב הרצל 5" found only Rishon LeZion, then Ramat Gan and Tel Aviv.
    rishon = place("הרצל 5, ראשון לציון", 31.97311, 34.80685, "PointAddress")
    searcher = ScriptedSearcher({"רחוב הרצל 5": [rishon], "הרצל 5 תל אביב - יפו": HERZL_5[::2]})
    result = await resolve_destination("רחוב הרצל 5", searcher, config())
    assert (result.status, result.latitude, result.confidence) == ("resolved", 32.06315, "low")


async def test_snapped_street_in_several_cities_keeps_low_confidence():
    streets = [place("בוגרשוב, חולון", 32.02), place("בוגרשוב, תל אביב - יפו", 32.0761, 34.77109)]
    result = await resolve_destination("בוגרשוב", FakeSearcher(streets), config())
    assert (result.source, result.label, result.confidence) == ("snapped", "כיכר דיזנגוף", "low")


# Live run 4: five addresses, none in the city that was named.
GORDON_12 = [
    place("גורדון 12, 5323518 גבעתיים, ישראל", 32.07625, 34.80803, "PointAddress"),
    place("גורדון 12, 5158816 בני ברק, ישראל", 32.0774, 34.83061, "PointAddress"),
    place("גורדון 12, 5843040 חולון, ישראל", 32.01264, 34.76578, "PointAddress"),
]


async def test_number_missing_in_the_named_home_city_falls_back_to_its_street():
    searcher = ScriptedSearcher(
        {
            "גורדון 12 תל אביב": GORDON_12,
            "גורדון 12 תל אביב - יפו": GORDON_12,
            "גורדון תל אביב - יפו": fixture_candidates("גורדון תל אביב - יפו"),
        }
    )
    result = await resolve_destination("גורדון 12 תל אביב", searcher, config(0))
    assert searcher.calls == [
        "גורדון 12 תל אביב",
        "גורדון 12 תל אביב - יפו",
        "גורדון תל אביב - יפו",
    ]
    assert (result.status, result.latitude) == ("resolved", 32.0817)
    assert (result.label, result.confidence) == ("י. ל. גורדון, תל אביב - יפו", "low")


async def test_place_outside_the_named_home_city_says_where_it_is():
    searcher = ScriptedSearcher({"גורדון 12 תל אביב": GORDON_12})
    result = await resolve_destination("גורדון 12 תל אביב", searcher, config(0))
    assert (result.label, result.confidence) == ("גורדון 12, גבעתיים", "low")


async def test_home_city_search_keeps_the_spelling_that_was_said():
    searcher = ScriptedSearcher({"רחוב המלך ג'ורג' 53, תל אביב": GORDON_12})
    await resolve_destination("רחוב המלך ג'ורג' 53, תל אביב", searcher, config(0))
    assert searcher.calls[1:] == ["המלך ג'ורג' 53, תל אביב - יפו", "המלך ג'ורג' תל אביב - יפו"]


async def test_address_in_the_named_home_city_is_found_by_its_official_name():
    queries = ("גורדון 12 תל אביב", "גורדון 12 תל אביב - יפו")
    searcher = ScriptedSearcher({query: fixture_candidates(query) for query in queries})
    result = await resolve_destination(queries[0], searcher, config(500))
    assert searcher.calls == list(queries)
    assert (result.status, result.source, result.confidence) == ("resolved", "geocoded", "high")
    assert (result.label, result.latitude) == ("י. ל. גורדון 12", 32.08242)


async def test_tel_aviv_district_is_not_the_city():
    # Live run 5: "גורדון, הרצליה, תל אביב, ישראל" is in Herzliya, in the Tel Aviv district.
    searcher = FakeSearcher(fixture_candidates("גורדון תל אביב"))
    result = await resolve_destination("גורדון 12 תל אביב", searcher, config(0))
    assert (result.label, result.confidence) == ("גורדון, גבעתיים", "low")


async def test_district_name_is_left_out_of_the_label():
    herzliya = fixture_candidates("גורדון תל אביב")[1]
    result = await resolve_destination("גורדון 12 תל אביב", FakeSearcher([herzliya]), config(0))
    assert (result.label, result.confidence) == ("גורדון, הרצליה", "low")


async def test_named_home_city_in_the_name_of_a_place_elsewhere_is_low_confidence():
    elsewhere = place("ביאליק תל אביב, חולון, ישראל", 32.02, place_type="PointOfInterest")
    result = await resolve_destination("ביאליק תל אביב", FakeSearcher([elsewhere]), config(0))
    assert (result.label, result.confidence) == ("ביאליק תל אביב, חולון", "low")

    home = place("ביאליק, תל אביב - יפו, ישראל", 32.0817)
    searcher = FakeSearcher([elsewhere, home])
    result = await resolve_destination("ביאליק תל אביב", searcher, config(0))
    assert (result.label, result.latitude, result.confidence) == ("ביאליק", 32.0817, "high")


async def test_home_city_itself_is_in_the_home_city():
    city = place("תל אביב - יפו, ישראל", 32.08, place_type="Locality")
    result = await resolve_destination("תל אביב", FakeSearcher([city]), config(0))
    assert (result.label, result.confidence) == ("תל אביב - יפו", "medium")


async def test_street_missing_from_the_home_city_is_found_live():
    query, at_home = "רחוב אבן גבירול", "אבן גבירול תל אביב - יפו"
    searcher = ScriptedSearcher({query: [FAR_STREET], at_home: fixture_candidates(at_home)})
    result = await resolve_destination(query, searcher, config(0))
    assert (result.latitude, result.confidence) == (32.08685, "low")


# Findings of the consolidated review.

RAMAT_GAN = place("הרצל 5, רמת גן, ישראל", 32.08053, 34.81925, "PointAddress")
HOLON = place("הרצל 5, חולון, ישראל", 32.02, 34.775, "PointAddress")
TEL_AVIV = place("הרצל 5, תל אביב - יפו, ישראל", 32.06315, 34.77002, "PointAddress")


async def test_address_with_initials_in_tel_aviv_is_the_same_address_as_in_other_cities():
    searcher = ScriptedSearcher(
        {
            "גורדון 12": fixture_candidates("גורדון 12 תל אביב"),
            "גורדון 12 תל אביב - יפו": fixture_candidates("גורדון 12 תל אביב - יפו"),
        }
    )
    result = await resolve_destination("גורדון 12", searcher, config())
    assert (result.status, result.latitude, result.confidence) == ("resolved", 32.08242, "low")
    assert result.label == "י. ל. גורדון 12, תל אביב - יפו"


@pytest.mark.parametrize("initials_first", [True, False])
async def test_initials_do_not_hide_the_same_address_in_one_search(initials_first):
    tel_aviv = fixture_candidates("גורדון 12 תל אביב - יפו")[0]
    places = [tel_aviv, GORDON_12[0]] if initials_first else [GORDON_12[0], tel_aviv]
    result = await resolve_destination("גורדון 12", FakeSearcher(places), config())
    assert (result.latitude, result.confidence) == (32.08242, "low")


async def test_longer_street_name_in_the_same_city_is_no_rival():
    streets = fixture_candidates("גורדון 12 תל אביב - יפו")[:2]
    result = await resolve_destination("גורדון 12", FakeSearcher(streets), config())
    assert (result.label, result.confidence) == ("י. ל. גורדון 12", "high")


async def test_business_named_after_a_street_is_not_that_street():
    street = place("ביאליק, תל אביב - יפו", 32.02)
    hotel = place("מלון ביאליק, הרצל 1, רמת גן", 32.07, place_type="PointOfInterest")
    result = await resolve_destination("רחוב ביאליק", FakeSearcher([street, hotel]), config(0))
    assert (result.latitude, result.confidence) == (32.02, "high")


@pytest.mark.parametrize("found", [TEL_AVIV, HOLON])
@pytest.mark.parametrize("query", ["הרצל 5 בת ים", "הרצל 5 בבת ים"])
async def test_named_city_of_two_letter_words_must_be_found(query, found):
    result = await resolve_destination(query, FakeSearcher([found]), config(0))
    city = "תל אביב - יפו" if found is TEL_AVIV else "חולון"
    assert (result.label, result.confidence) == (f"הרצל 5, {city}", "low")


async def test_named_city_of_two_letter_words_is_found():
    bat_yam = place("הרצל 5, בת ים, ישראל", 32.025, 34.745, "PointAddress")
    searcher = FakeSearcher([TEL_AVIV, HOLON, bat_yam])
    result = await resolve_destination("הרצל 5 בת ים", searcher, config(0))
    assert (result.label, result.latitude, result.confidence) == ("הרצל 5", 32.025, "high")


async def test_short_word_tells_two_cities_apart():
    hasharon = place("הרצל 5, רמת השרון, ישראל", 32.14, 34.84, "PointAddress")
    result = await resolve_destination("הרצל 5 רמת גן", FakeSearcher([hasharon]), config(0))
    assert (result.label, result.confidence) == ("הרצל 5, רמת השרון", "low")


@pytest.mark.parametrize(
    "query", ["שד' הרצל 5 תל אביב", "רח' הרצל 5 תל אביב", "Herzl 5 in Tel Aviv"]
)
async def test_short_words_that_name_nothing_are_not_required(query):
    home = place("Herzl 5, תל אביב - יפו, ישראל", 32.06315, place_type="PointAddress")
    searcher = FakeSearcher([home if query.isascii() else TEL_AVIV])
    result = await resolve_destination(query, searcher, config(0))
    assert result.confidence == "high"


@pytest.mark.parametrize(
    ("query", "home", "elsewhere"),
    [
        ("רחוב בן יהודה", "בן יהודה", "אור יהודה"),
        ("השרון 5", "השרון 5", "רמת השרון"),
    ],
)
@pytest.mark.parametrize("home_first", [True, False])
async def test_one_spoken_word_is_not_both_the_street_and_the_city(
    query, home, elsewhere, home_first
):
    places = [place(f"{home}, תל אביב - יפו", 32.08), place(f"{home}, {elsewhere}", 32.03, 34.85)]
    searcher = FakeSearcher(places if home_first else places[::-1])
    result = await resolve_destination(query, searcher, config(0))
    assert (result.latitude, result.confidence) == (32.08, "low")
    assert result.label == f"{home}, תל אביב - יפו"


async def test_street_sharing_a_word_with_its_city_does_not_stop_the_home_city_search():
    searcher = FakeSearcher([place("השרון 5, רמת השרון", 32.14, 34.84, "PointAddress")])
    await resolve_destination("השרון 5", searcher, config(0))
    assert [call[0] for call in searcher.calls] == ["השרון 5", "השרון 5 תל אביב - יפו"]


async def test_word_said_twice_names_the_street_and_the_city():
    street = place("ירושלים, ירושלים, ישראל", 31.78, 35.21)
    searcher = FakeSearcher([JERUSALEM_STREET, street])
    result = await resolve_destination("רחוב ירושלים ירושלים", searcher, config(0))
    assert result.status == "out_of_area"


async def test_mall_on_the_street_it_is_named_after_is_unchanged():
    searcher = FakeSearcher(fixture_candidates("דיזנגוף סנטר"))
    result = await resolve_destination("דיזנגוף סנטר", searcher, config())
    assert (result.label, result.latitude) == ("דיזנגוף סנטר", 32.07514)
    assert (result.source, result.confidence) == ("geocoded", "medium")
    assert len(searcher.calls) == 1


@pytest.mark.parametrize(
    "query",
    [
        "הרצל 5 גבעתיים",
        "הרצל 5 תל אביב",
        "Herzl 5 Tel Aviv",
        "Herzl 5 Tel-Aviv",
        "Herzl 5 Givatayim",
    ],
)
async def test_low_confidence_label_says_which_city(query):
    result = await resolve_destination(query, FakeSearcher([HOLON]), config(0))
    assert (result.label, result.confidence) == ("הרצל 5, חולון", "low")


@pytest.mark.parametrize("city", ["Tel Aviv", "Tel-Aviv", "tel aviv-yafo", "Tel Aviv Jaffa"])
@pytest.mark.parametrize("label_city", ["תל אביב - יפו, ישראל", "Tel Aviv-Yafo, Israel"])
async def test_tel_aviv_said_in_english_is_the_home_city(city, label_city):
    home = place(f"Herzl 5, {label_city}", 32.06315, place_type="PointAddress")
    elsewhere = place("Herzl 5, Holon, Israel", 32.02, place_type="PointAddress")
    searcher = FakeSearcher([elsewhere, home])
    result = await resolve_destination(f"Herzl 5 {city}", searcher, config(0))
    assert (result.label, result.latitude, result.confidence) == ("Herzl 5", 32.06315, "high")
    assert len(searcher.calls) == 1


async def test_tel_aviv_said_in_english_is_searched_by_its_official_name():
    searcher = ScriptedSearcher({"Herzl 5 Tel Aviv": [HOLON]})
    await resolve_destination("Herzl 5 Tel Aviv", searcher, config(0))
    assert searcher.calls[1:] == ["Herzl 5 תל אביב - יפו", "Herzl תל אביב - יפו"]


class FailingRepeatSearcher(ScriptedSearcher):
    """Answers the first search; every later one fails or hangs."""

    def __init__(self, first: list[PlaceCandidate], hang: bool = False):
        super().__init__({})
        self._first, self._hang = first, hang

    async def search(self, text, bias_lat, bias_lon, max_results=5):
        self.calls.append(text)
        if len(self.calls) == 1:
            return self._first
        if self._hang:
            await asyncio.sleep(60)
        raise PlaceSearchError("place search failed")


@pytest.mark.parametrize("hang", [False, True])
async def test_failed_repeat_search_keeps_the_first_answer(hang, monkeypatch):
    monkeypatch.setattr(
        "services.ai_service.voice.resolve.REPEAT_SEARCH_TIMEOUT_S", 0.01, raising=False
    )
    searcher = FailingRepeatSearcher([HOLON], hang)
    async with asyncio.timeout(1):
        result = await resolve_destination("הרצל 5", searcher, config(0))
    assert len(searcher.calls) == 2
    # Low: Tel Aviv was not checked, so it is a guess, and one not worth remembering.
    assert (result.status, result.label, result.confidence) == ("resolved", "הרצל 5, חולון", "low")
    assert result.is_provisional
    assert "is_provisional" not in result.model_dump()


async def test_cancelling_the_whole_request_is_not_swallowed():
    searcher = FailingRepeatSearcher([HOLON], hang=True)
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(resolve_destination("הרצל 5", searcher, config(0)), 0.05)


async def test_complete_answer_is_not_provisional():
    result = await resolve_destination("הרצל 5 תל אביב", FakeSearcher([TEL_AVIV]), config(0))
    assert not result.is_provisional


# Rulings after the re-review.


async def test_only_result_in_a_city_that_was_not_named_is_a_guess():
    searcher = ScriptedSearcher({"הרצל 5": [HOLON]})
    result = await resolve_destination("הרצל 5", searcher, config(0))
    assert searcher.calls == ["הרצל 5", "הרצל 5 תל אביב - יפו"]
    assert (result.status, result.label, result.confidence) == ("resolved", "הרצל 5, חולון", "low")
    assert not result.is_provisional


@pytest.mark.parametrize(
    ("query", "label", "confidence"),
    [
        # The name shares a word with its city, or the street is named like it: not said as a city.
        ("השרון 5", "השרון 5, רמת השרון", "low"),
        ("הרצליה 5", "הרצליה 5, הרצליה", "low"),
        ("הרצליה 5 הרצליה", "הרצליה 5, הרצליה", "high"),
        ("הרצל 5 רמת גן", "הרצל 5, רמת גן", "high"),
        ("הרצל 5 בבת ים", "הרצל 5, בת ים", "high"),
    ],
)
async def test_confidence_outside_tel_aviv_needs_the_city_to_be_said(query, label, confidence):
    searcher = FakeSearcher([place(f"{label}, ישראל", 32.05, place_type="PointAddress")])
    result = await resolve_destination(query, searcher, config(0))
    assert result.confidence == confidence
    assert result.label == (label if confidence == "low" else label.split(",")[0])


async def test_word_from_the_street_of_a_place_does_not_name_its_city():
    cafe = place("קפה נגה, ביאליק 3, רמת גן", 32.08, place_type="PointOfInterest")
    result = await resolve_destination("קפה נגה ביאליק", FakeSearcher([cafe]), config(0))
    assert (result.label, result.confidence) == ("קפה נגה, ביאליק 3, רמת גן", "low")


@pytest.mark.parametrize(
    ("query", "label", "place_type"),
    [
        ("חולון", "חולון, ישראל", "Locality"),
        ("מוזיאון העיצוב חולון", "מוזיאון העיצוב חולון, פנחס אילון 8, חולון", "PointOfInterest"),
    ],
)
async def test_city_said_in_the_name_of_a_place_is_said(query, label, place_type):
    searcher = FakeSearcher([place(label, 32.02, place_type=place_type)])
    result = await resolve_destination(query, searcher, config(0))
    assert (result.label, result.confidence) == (query, "medium")


DIZENGOFF_50 = place("דיזנגוף 50, 64332 תל אביב - יפו, ישראל", 32.0751, 34.7757, "PointAddress")
DIZENGOFF = place("דיזנגוף, תל אביב - יפו, ישראל", 32.0858, 34.7745, "Street")


@pytest.mark.parametrize(
    "city",
    ['ת"א', "ת״א", "ת''א", "תא", 'בת"א', "תל-אביב", "תל־אביב", "תל אביב יפו", "תל־אביב־יפו"],
)
@pytest.mark.parametrize(
    ("said", "found"), [("דיזנגוף 50", DIZENGOFF_50), ("רחוב דיזנגוף", DIZENGOFF)]
)
async def test_every_way_to_say_tel_aviv_is_the_home_city(said, found, city):
    ramat_gan = place(found.label.split(",")[0] + ", רמת גן", 32.08, 34.82, found.place_type)
    searcher = FakeSearcher([ramat_gan, found])
    result = await resolve_destination(f"{said} {city}", searcher, config(0))
    assert (result.latitude, result.confidence) == (found.lat, "high")
    assert len(searcher.calls) == 1


@pytest.mark.parametrize(
    ("city", "searched"),
    [
        ('ת"א', "תל אביב - יפו"),
        ("ת״א", "תל אביב - יפו"),
        ("תא", "תל אביב - יפו"),
        ('בת"א', "בתל אביב - יפו"),
        ("תל־אביב", "תל אביב - יפו"),
    ],
)
async def test_short_name_is_searched_by_its_official_name(city, searched):
    searcher = ScriptedSearcher({f"הרצל 5 {city}": [HOLON]})
    await resolve_destination(f"הרצל 5 {city}", searcher, config(0))
    assert searcher.calls[1:] == [f"הרצל 5 {searched}", f"הרצל {searched}"]


async def test_letters_of_the_short_name_inside_a_word_are_not_the_city():
    searcher = ScriptedSearcher({"תאשור 5": [HOLON]})
    await resolve_destination("תאשור 5", searcher, config(0))
    assert searcher.calls[1:] == ["תאשור 5 תל אביב - יפו"]


@pytest.mark.parametrize(
    "query", ["דיזנגוף מס' 50 תל אביב", 'ד"ר דיזנגוף 50', "ד״ר דיזנגוף 50", "לי דיזנגוף 50"]
)
async def test_abbreviations_and_small_words_do_not_lower_confidence(query):
    searcher = FakeSearcher([DIZENGOFF_50])
    result = await resolve_destination(query, searcher, config(0))
    assert (result.label, result.confidence) == ("דיזנגוף 50", "high")
    assert len(searcher.calls) == 1


HAIFA = place("הרצל 5, חיפה, ישראל", 32.81, 35.0, "PointAddress")


@pytest.mark.parametrize("hang", [False, True])
@pytest.mark.parametrize("query", ["הרצל 5", "הרצל 5 תל אביב"])
async def test_out_of_area_is_not_answered_when_tel_aviv_was_not_checked(query, hang, monkeypatch):
    monkeypatch.setattr("services.ai_service.voice.resolve.REPEAT_SEARCH_TIMEOUT_S", 0.01)
    with pytest.raises(PlaceSearchError):
        await resolve_destination(query, FailingRepeatSearcher([HAIFA], hang), config(0))


@pytest.mark.parametrize(("query", "calls"), [("הרצל 5", 2), ("הרצל 5 חיפה", 1)])
async def test_checked_out_of_area_answer_stays_out_of_area(query, calls):
    searcher = ScriptedSearcher({query: [HAIFA]})
    result = await resolve_destination(query, searcher, config(0))
    assert (result.status, len(searcher.calls)) == ("out_of_area", calls)


async def test_region_after_a_city_is_not_its_city():
    # As in "אילת, דרום, ישראל": what follows a city is its region or district.
    holon = place("חולון, תל אביב, ישראל", 32.02, place_type="Locality")
    result = await resolve_destination("חולון", FakeSearcher([holon]), config(0))
    assert (result.label, result.confidence) == ("חולון", "medium")

    result = await resolve_destination("אילת", FakeSearcher([EILAT]), config(0))
    assert (result.status, result.confidence) == ("out_of_area", "medium")

    result = await resolve_destination("חולון תל אביב", FakeSearcher([holon]), config(0))
    assert result.confidence == "low"


# Final review: a landmark name with something else beside it, and missing house numbers.


@pytest.mark.parametrize("snap_radius_m", [0, 500])
@pytest.mark.parametrize("query", ["אבן גבירול 999 תל אביב", "אבן גבירול 999"])
async def test_street_without_the_spoken_house_number_is_a_guess(query, snap_radius_m):
    result = await resolve_destination(query, FakeSearcher([HOME_STREET]), config(snap_radius_m))
    assert (result.status, result.confidence) == ("resolved", "low")


async def test_snapped_street_without_the_spoken_house_number_is_a_guess():
    street = place("בוגרשוב, תל אביב - יפו", 32.0761, 34.77109)
    result = await resolve_destination("בוגרשוב 955", FakeSearcher([street]), config(500))
    assert (result.source, result.spoken_as, result.confidence) == ("snapped", "בוגרשוב", "low")


def captured(*queries: str) -> ScriptedSearcher:
    return ScriptedSearcher({query: fixture_candidates(query) for query in queries})


async def test_mall_of_the_same_chain_in_another_city_is_that_mall():
    result = await resolve_destination("עזריאלי חולון", captured("עזריאלי חולון"), config())
    assert (result.source, result.label) == ("geocoded", "מרכז עזריאלי חולון")
    assert result.latitude == 32.00709


@pytest.mark.parametrize(
    "query", ["עזריאלי ירושלים", "קניון עזריאלי חיפה", "כיכר רבין ירושלים", "שרונה נתניה"]
)
async def test_landmark_name_with_a_far_city_is_never_a_confident_tel_aviv_answer(query):
    repeat = f"{query} תל אביב - יפו"
    searcher = captured(query, *([repeat] if repeat in FIXTURES else []))
    result = await resolve_destination(query, searcher, config())
    if result.status == "resolved":
        # Amazon knows no such place there. The question has to say that this one is in Tel Aviv.
        assert (result.source, result.confidence) == ("geocoded", "low")
        assert "תל אביב" in result.label
    else:
        assert result.status == "out_of_area"


async def test_street_of_a_landmark_alias_is_the_street():
    result = await resolve_destination("גורדון גבעתיים", captured("גורדון גבעתיים"), config())
    assert (result.source, result.latitude, result.confidence) == ("geocoded", 32.07686, "high")

    searcher = captured("רחוב גורדון", "גורדון תל אביב - יפו")
    result = await resolve_destination("רחוב גורדון", searcher, config())
    assert (result.source, result.spoken_as, result.confidence) == (
        "snapped",
        "י. ל. גורדון",
        "low",
    )


async def test_part_of_a_landmark_name_that_is_a_road_is_not_the_park():
    result = await resolve_destination("מנחם בגין", captured("מנחם בגין"), config())
    assert (result.spoken_as, result.confidence) == ("דרך מנחם בגין", "low")
    assert result.label == "מרכז עזריאלי"


async def test_existing_house_number_is_still_exact():
    query = "אבן גבירול 200 תל אביב"
    result = await resolve_destination(query, captured(query), config())
    assert (result.label, result.confidence) == ("אבן גבירול 200", "high")


# Owner decision: the destination is applied by default, so the server chooses and says when to ask.

NEAR_HOLON = (32.015, 34.778)


async def test_position_of_the_driver_chooses_between_places_of_the_same_name():
    result = await resolve_destination("הרצל 5", FakeSearcher(HERZL_5), config(), NEAR_HOLON)
    assert (result.status, result.label) == ("resolved", "הרצל 5, חולון")
    assert [c.label for c in result.candidates] == ["הרצל 5, תל אביב - יפו", "הרצל 5, רמת גן"]
    assert not result.confirm_recommended


async def test_position_of_the_driver_chooses_inside_the_named_city():
    lats = [32.08, north_of(32.08, 900)]
    searcher = FakeSearcher([place(f"הרצל 5, 524522{i} רמת גן", lat) for i, lat in enumerate(lats)])
    result = await resolve_destination("הרצל 5 רמת גן", searcher, config(0), (lats[1], 34.8))
    assert (result.latitude, [c.latitude for c in result.candidates]) == (lats[1], [lats[0]])


async def test_position_never_overrides_what_was_said():
    result = await resolve_destination(
        "הרצל 5 תל אביב", FakeSearcher(HERZL_5), config(), NEAR_HOLON
    )
    assert (result.label, result.confidence, result.candidates) == ("הרצל 5", "high", [])


async def test_position_outside_the_service_area_is_ignored():
    # From Eilat the southernmost place would always win, which says nothing about the destination.
    result = await resolve_destination(
        "הרצל 5", FakeSearcher(HERZL_5), config(), (29.5577, 34.9519)
    )
    assert result.label == "הרצל 5, תל אביב - יפו"


async def test_snapped_street_keeps_the_same_street_elsewhere_as_a_candidate():
    streets = [place("בוגרשוב, חולון", 32.02), place("בוגרשוב, תל אביב - יפו", 32.0761, 34.77109)]
    result = await resolve_destination("בוגרשוב", FakeSearcher(streets), config())
    assert (result.source, result.confirm_recommended) == ("snapped", False)
    assert [c.label for c in result.candidates] == ["בוגרשוב, חולון"]


@pytest.mark.parametrize(
    ("query", "found"),
    [
        ("הרצל 5 גבעתיים", HOLON),
        ("הרצל 5 בגבעתיים", HOLON),
        ("הרצל 5 תל אביב", HOLON),
        ('הרצל 5 ת"א', HOLON),
        ("Herzl 5 Tel Aviv", HOLON),
        ("Herzl 5 Givatayim", HOLON),
        ("הרצל 5 בת ים", TEL_AVIV),
        ("הרצל 5 רמת גן", place("הרצל 5, רמת השרון, ישראל", 32.14, 34.84, "PointAddress")),
        ('הרצל 5 ר"ג', HOLON),
        # Only the street named after the city was found, not what was asked for in the city.
        ("הרצל ירושלים", place("שדרות ירושלים, תל אביב - יפו", 32.05)),
        ("רחוב ירושלים ירושלים", JERUSALEM_STREET),
    ],
)
async def test_another_city_than_the_named_one_is_confirmed(query, found):
    result = await resolve_destination(query, FakeSearcher([found]), config(0))
    assert (result.status, result.confirm_recommended) == ("resolved", True)


async def test_named_small_town_known_only_from_the_results_is_confirmed():
    azor = place("ויצמן 5, אזור, ישראל", 32.02, 34.80, "PointAddress")
    other = place("הרצל 5, חולון, ישראל", 32.02, 34.775, "PointAddress")
    result = await resolve_destination("הרצל 5 אזור", FakeSearcher([other, azor]), config(0))
    assert (result.label, result.confirm_recommended) == ("הרצל 5, חולון", True)


@pytest.mark.parametrize(
    "city",
    (
        *("גני תקווה", "גני תקוה", "כפר שמריהו", "סביון", "אלעד", "בית דגן", "אור יהודה", "יהוד"),
        *("קריית אונו", "גבעת שמואל", "רמת השרון", "הרצליה", "פתח תקווה", "בני ברק", "רמת גן"),
        *("גבעתיים", "חולון", "בת ים", "ראשון לציון", "לוד", "רמלה", "נס ציונה", "רחובות"),
        *("כפר סבא", "רעננה", "הוד השרון", "ראש העין", "באר יעקב", "שוהם", "יבנה", "גדרה"),
        *("קריית עקרון", "אבן יהודה", "כפר חב״ד", "כפר קאסם", "Ganei Tikva", "Savyon"),
    ),
)
async def test_every_town_of_the_service_area_is_known(city):
    result = await resolve_destination(f"הרצל 5 {city}", FakeSearcher([TEL_AVIV]), config(0))
    assert (result.confidence, result.confirm_recommended) == ("low", True)


@pytest.mark.parametrize(
    "query", ["אזור אבן גבירול", "באזור אבן גבירול", "איזור אבן גבירול", "אבן גבירול באזור"]
)
@pytest.mark.parametrize("has_azor_result", [False, True])
async def test_the_word_for_area_is_not_the_town_of_azor(query, has_azor_result):
    found = [place("אבן גבירול, תל אביב - יפו", 32.08, 34.781)]
    if has_azor_result:
        found.append(place("ויצמן, אזור, ישראל", 32.02, 34.80))
    result = await resolve_destination(query, FakeSearcher(found), config(0))
    assert result.label.startswith("אבן גבירול")
    assert not result.confirm_recommended


async def test_azor_after_the_address_is_the_town():
    result = await resolve_destination("הרצל 5 אזור", FakeSearcher([TEL_AVIV]), config(0))
    assert result.confirm_recommended


@pytest.mark.parametrize("query", ["כיכר רבין ירושלים", "שרונה נתניה"])
async def test_landmark_of_tel_aviv_said_with_a_far_city_is_confirmed(query):
    repeat = f"{query} תל אביב - יפו"
    searcher = captured(query, *([repeat] if repeat in FIXTURES else []))
    result = await resolve_destination(query, searcher, config())
    assert result.status == "out_of_area" or result.confirm_recommended


@pytest.mark.parametrize(
    ("query", "found"),
    [
        ("רחוב בוגרשוב", place("בוגרשוב, תל אביב - יפו", 32.0761, 34.77109)),
        ("הרצל 5", HOLON),  # no city was named
        ("אבן גבירול 999 תל אביב", HOME_STREET),
        ("בוגרשוב 955", place("בוגרשוב, תל אביב - יפו", 32.0761, 34.77109)),
        ("רחוב בן יהודה", place("בן גוריון, תל אביב - יפו", 32.083)),
        ("רחוב ירושלים", JERUSALEM_STREET),
        ("הרצל 5 רמת גן", RAMAT_GAN),
        ('הרצל 5 ר"ג', RAMAT_GAN),
        ("Herzl 5 Holon", HOLON),
        ("הרצל 5 קריית אונו", place("הרצל 5, קרית אונו, ישראל", 32.06, 34.85, "PointAddress")),
        ("שדרות רוטשילד 10", place("הרצל 10, חולון", 32.02)),  # not the city of Sderot
        ("רחוב ברג", place("ברג, תל אביב - יפו", 32.05)),  # not "in ר"ג"
        ("רחבת התיאטרון", place("רחבת הבימה, תל אביב - יפו", 32.05)),  # not Rehovot
        ("לוינסקי בת ים", place("בת ים, תל אביב, ישראל", 32.01388, 34.74874, "Locality")),
    ],
)
async def test_everything_else_is_applied_without_a_question(query, found):
    result = await resolve_destination(query, FakeSearcher([found]), config())
    assert (result.status, result.confirm_recommended) == ("resolved", False)


async def test_landmark_and_far_results_recommend_no_confirmation():
    for query, places in (("כיכר דיזנגוף", []), ("אילת", [EILAT]), ("גלגבלוש", [])):
        result = await resolve_destination(query, FakeSearcher(places), config())
        assert not result.confirm_recommended
