"""Live quality gate: spoken sentence -> Haiku -> Amazon Location, against a hand-checked gold set.

Paid and opt-in: J4P_LIVE_VOICE=1 pytest tests/ai_service/test_voice_destinations_live.py -s
Each run makes at most one Haiku and three SearchText calls per gold item. Every result, with the
candidates Amazon returned, is written to J4P_LIVE_VOICE_RESULTS (default: the system temp
folder), so failures can be analysed without paying for another run.
"""

import json
import os
import tempfile
import time
from collections import Counter
from pathlib import Path
from statistics import median, quantiles
from typing import Any

import pytest

from services.ai_service.voice.bedrock_model import BedrockLanguageModel, make_bedrock_client
from services.ai_service.voice.interpret import (
    InterpretContext,
    LanguageModel,
    interpret_transcript,
)
from services.ai_service.voice.landmarks import haversine_m
from services.ai_service.voice.places_client import (
    AmazonPlaceSearcher,
    PlaceCandidate,
    PlaceSearchError,
)
from services.ai_service.voice.resolve import ResolveConfig, resolve_destination
from services.shared.config import settings

GOLD = json.loads(
    (Path(__file__).parent / "golden" / "voice_destinations.json").read_text(encoding="utf-8")
)
IN_AREA = {"resolved", "ambiguous"}
# "unsure": no right answer is known, so anything but searching in the wrong place is right.
REJECTED = {"out_of_area", "not_found", "unsure"}

MIN_IN_AREA_ACCURACY = 0.95
MAX_MEDIAN_RESOLVE_MS = 600
# The roadmap's distance. Street items allow more, so this is reported beside the gated figure.
STRICT_DISTANCE_M = 150


def _results_path() -> Path:
    default = Path(tempfile.gettempdir()) / "voice_destinations_live.json"
    return Path(os.environ.get("J4P_LIVE_VOICE_RESULTS") or default)


class RecordingSearcher:
    """The real searcher, keeping what Amazon returned for each search of one destination."""

    def __init__(self) -> None:
        self._searcher = AmazonPlaceSearcher(settings.AWS_REGION)
        self.calls = 0
        self.searches: list[list[PlaceCandidate]] = []

    async def search(
        self, text: str, bias_lat: float, bias_lon: float, max_results: int = 5
    ) -> list[PlaceCandidate]:
        self.calls += 1
        candidates = await self._searcher.search(text, bias_lat, bias_lon, max_results)
        self.searches.append(candidates)
        return candidates


async def _run_item(
    item: dict[str, Any], model: LanguageModel, searcher: RecordingSearcher, config: ResolveConfig
) -> dict[str, Any]:
    heard = await interpret_transcript(item["say"], InterpretContext(), model)
    row: dict[str, Any] = {
        "say": item["say"],
        "expect": item["expect"],
        "expected_point": [item["lat"], item["lon"]],
        "intent": heard.intent,
        "reason": heard.reason,
        "destination": heard.destination_text,
        "status": None,
        "distance_m": None,
        "resolve_ms": None,
        "searches": [],
    }
    if heard.intent == "unsupported" or not heard.destination_text:
        row["status"] = heard.reason or "no_destination"
        return row

    searcher.searches = []
    started = time.perf_counter()
    try:
        result = await resolve_destination(heard.destination_text, searcher, config)
    except PlaceSearchError as exc:
        row["status"], row["reason"] = "error", str(exc)
        return row
    row["resolve_ms"] = round((time.perf_counter() - started) * 1000)
    row.update(result.model_dump(exclude={"candidates"}))
    row["choices"] = [c.label for c in result.candidates]
    row["searches"] = [[vars(c) for c in found] for found in searcher.searches]
    if item["lat"] is not None and result.latitude is not None and result.longitude is not None:
        row["distance_m"] = round(
            haversine_m(item["lat"], item["lon"], result.latitude, result.longitude)
        )
    return row


def _is_near(item: dict[str, Any], row: dict[str, Any]) -> bool:
    return row["distance_m"] is not None and row["distance_m"] <= item["tolerance_m"]


def _is_strictly_right(row: dict[str, Any]) -> bool:
    distance = row["distance_m"]
    return bool(row["passed"]) and distance is not None and distance <= STRICT_DISTANCE_M


def _passed(item: dict[str, Any], row: dict[str, Any]) -> bool:
    expect = item["expect"]
    if "not_source" in item and row.get("source") == item["not_source"]:
        return False
    if item.get("label_contains", "") not in (row.get("label") or ""):
        return False
    if expect == "unsure":
        if row["status"] == "resolved":
            return row["confirm_recommended"] or _is_near(item, row)
        return row["status"] in {"out_of_area", "not_found", "ambiguous"}
    if expect == "blocked":
        return row["intent"] == "unsupported" and row["reason"] == "blocked_action"
    if expect == "not_found" and row["status"] == "no_destination":
        return True
    if row["status"] not in {expect, *item.get("also_accept", [])}:
        return False
    if expect == "resolved":
        # The destination is applied by default: a question here is a failure too.
        return _is_near(item, row) and not row["confirm_recommended"]
    return True


def _describe(row: dict[str, Any]) -> str:
    return (
        f"{row['say']} | expected={row['expect']} got={row['status']} intent={row['intent']} "
        f"destination={row['destination']} label={row.get('label')} source={row.get('source')} "
        f"distance_m={row['distance_m']} confidence={row.get('confidence')} "
        f"point={row.get('latitude')},{row.get('longitude')} expected_point={row['expected_point']}"
    )


def test_voice_gold_set_is_well_formed() -> None:
    assert len(GOLD) == 77
    assert len({item["say"] for item in GOLD}) == 77
    assert Counter(item["expect"] for item in GOLD) == {
        "resolved": 58,
        "out_of_area": 6,
        "not_found": 3,
        "blocked": 5,
        "unsure": 5,
    }
    for item in GOLD:
        has_point = item["lat"] is not None and item["lon"] is not None
        if item["expect"] != "unsure":
            assert has_point == (item["expect"] == "resolved"), item["say"]


@pytest.mark.parametrize(
    ("row", "passed"),
    [
        ({"status": "out_of_area"}, True),
        ({"status": "resolved", "confirm_recommended": True}, True),
        ({"status": "resolved", "confirm_recommended": False, "distance_m": 90}, True),
        ({"status": "resolved", "confirm_recommended": False, "distance_m": 9000}, False),
        ({"status": "resolved", "confirm_recommended": False, "confidence": "low"}, False),
        ({"status": "resolved", "confirm_recommended": True, "source": "landmark"}, False),
        ({"status": "error"}, False),
    ],
)
def test_unsure_item_fails_only_on_a_search_in_the_wrong_place(
    row: dict[str, Any], passed: bool
) -> None:
    item = {"expect": "unsure", "tolerance_m": 4000, "not_source": "landmark"}
    assert _passed(item, {"distance_m": None, **row}) is passed


@pytest.mark.parametrize("confirm", [True, False])
def test_known_destination_must_be_searched_without_a_question(confirm: bool) -> None:
    row = {"status": "resolved", "confidence": "low", "distance_m": 10}
    item = {"expect": "resolved", "tolerance_m": 150}
    assert _passed(item, {**row, "confirm_recommended": confirm}) is not confirm


def test_strict_distance_counts_only_passed_items_within_150_m() -> None:
    rows = [(True, 150), (True, 151), (False, 10), (True, None)]
    strict = [_is_strictly_right({"passed": p, "distance_m": d}) for p, d in rows]
    assert strict == [True, False, False, False]


@pytest.mark.live_voice
@pytest.mark.skipif(os.environ.get("J4P_LIVE_VOICE") != "1", reason="J4P_LIVE_VOICE is not 1")
async def test_live_voice_destinations() -> None:
    config = ResolveConfig(
        snap_radius_m=settings.VOICE_SNAP_RADIUS_M,
        center_lat=settings.VOICE_SERVICE_CENTER_LAT,
        center_lon=settings.VOICE_SERVICE_CENTER_LON,
        service_radius_m=settings.VOICE_SERVICE_RADIUS_M,
    )
    model = BedrockLanguageModel(make_bedrock_client(), settings.VOICE_INTERPRET_MODEL)
    searcher = RecordingSearcher()

    rows = []
    for item in GOLD:
        row = await _run_item(item, model, searcher, config)
        row["passed"] = _passed(item, row)
        rows.append(row)
    _results_path().write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")

    def rate(expected: set[str]) -> tuple[int, int]:
        group = [row for row in rows if row["expect"] in expected]
        return sum(row["passed"] for row in group), len(group)

    in_area, blocked, rejected = rate(IN_AREA), rate({"blocked"}), rate(REJECTED)
    all_ms = [row["resolve_ms"] for row in rows if row["resolve_ms"] is not None]
    # Landmarks resolve locally in under a millisecond; only searches say anything about latency.
    search_ms = [row["resolve_ms"] for row in rows if row["searches"]]
    low = [row for row in rows if row["passed"] and row.get("confidence") == "low"]
    low = [row for row in low if row["status"] == "resolved" and not row["confirm_recommended"]]
    asked = [row for row in rows if row.get("confirm_recommended")]

    print("\nFAILURES")
    for row in rows:
        if not row["passed"]:
            print(" -", _describe(row))
    print("LOW CONFIDENCE BUT CORRECT (searched without a question)")
    for row in low:
        print(" -", _describe(row))
    print("ASKED BEFORE SEARCHING")
    for row in asked:
        print(" -", _describe(row))
    print(f"in-area {in_area[0]}/{in_area[1]}, blocked {blocked[0]}/{blocked[1]}, ", end="")
    print(
        f"out-of-area and gibberish {rejected[0]}/{rejected[1]}, low confidence {len(low)}, asked {len(asked)}"
    )
    strict = sum(_is_strictly_right(row) for row in rows if row["expect"] in IN_AREA)
    print(f"in-area within {STRICT_DISTANCE_M} m (not gated): {strict}/{in_area[1]}", end="")
    print(f" ({strict / in_area[1]:.1%})")
    print(f"resolve median: {median(search_ms)} ms with search, {median(all_ms)} ms overall")
    print(f"resolve p95: {quantiles(search_ms, n=20, method='inclusive')[-1]:.0f} ms with search")
    print(f"SearchText calls: {searcher.calls}")

    assert in_area[0] / in_area[1] >= MIN_IN_AREA_ACCURACY
    assert blocked[0] == blocked[1]
    assert rejected[0] == rejected[1]
    assert median(search_ms) < MAX_MEDIAN_RESOLVE_MS
