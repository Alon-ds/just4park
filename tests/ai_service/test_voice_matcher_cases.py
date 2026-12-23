"""The landmark matcher against the table that the web matcher is tested with too (no AWS).

`services/ai_service/voice/matcher_cases.json` is read here and by
`frontend/src/lib/matcher-cases.test.ts`, so the two implementations cannot drift apart unnoticed.

expect: `landmark:<id>` is answered from the landmark list without a search; `search` goes to place
search; `none` is only a kind of place ("square"), so it names no landmark either.
web: `apply` uses the landmark at once, `suggest` offers several, `resolver` asks the server.
"""

import json
from pathlib import Path

import pytest

from services.ai_service.voice import landmarks
from services.ai_service.voice.landmarks import LANDMARKS, match_landmark
from services.ai_service.voice.places_client import PlaceCandidate
from services.ai_service.voice.resolve import ResolveConfig, resolve_destination

CASES = json.loads(
    Path(landmarks.__file__).with_name("matcher_cases.json").read_text(encoding="utf-8")
)
CONFIG = ResolveConfig(
    snap_radius_m=500, center_lat=32.0780, center_lon=34.7740, service_radius_m=25_000
)


class CountingSearcher:
    def __init__(self) -> None:
        self.calls = 0

    async def search(
        self, text: str, bias_lat: float, bias_lon: float, max_results: int = 5
    ) -> list[PlaceCandidate]:
        self.calls += 1
        return []


def test_table_is_well_formed() -> None:
    assert len({case["text"] for case in CASES}) == len(CASES)
    known = {f"landmark:{lm.id}" for lm in LANDMARKS}
    for case in CASES:
        assert case["expect"] in known | {"search", "none"}, case["text"]
        assert case["web"] in {"apply", "suggest", "resolver"}, case["text"]
        # Whatever the web applies without asking, the server must recognise as well.
        assert (case["web"] == "apply") == case["expect"].startswith("landmark:"), case["text"]


@pytest.mark.parametrize("case", CASES, ids=[case["text"] for case in CASES])
async def test_server_matcher_agrees_with_the_table(case: dict[str, str]) -> None:
    found = match_landmark(case["text"])
    searcher = CountingSearcher()
    result = await resolve_destination(case["text"], searcher, CONFIG)
    if case["expect"].startswith("landmark:"):
        assert found is not None
        assert f"landmark:{found.id}" == case["expect"]
        assert (result.source, result.label, result.confidence) == ("landmark", found.name, "high")
        assert searcher.calls == 0
    else:
        assert found is None
        assert result.status == "not_found"
        assert searcher.calls == 1
