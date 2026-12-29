from datetime import UTC, datetime

import pytest

from services.prediction_service import event_football as fb

NOW = datetime(2026, 12, 29, 12, tzinfo=UTC)
VENUE = {"intCapacity": "29150"}


def match(**kw):
    base = {
        "idEvent": "1",
        "strEvent": "Maccabi Tel Aviv vs Hapoel Be'er Sheva",
        "strTimestamp": "2026-12-30T18:30:00",
        "strTimeLocal": "21:30:00",  # known wrong field: must be ignored
        "idVenue": "18008",
        "strStatus": "NS",
        "strPostponed": "no",
        "strLeague": "Israeli Premier League",
    }
    return {**base, **kw}


def test_match_uses_utc_timestamp_not_the_wrong_local_field():
    r = fb.evaluate_match(match(), VENUE, now=NOW)
    assert r["prediction_eligible"] == "true"
    assert r["event_start"] == "2026-12-30T20:30:00+02:00"  # 18:30Z, not 21:30
    assert r["event_end"] == "" and r["venue_capacity"] == "29150"
    assert (r["venue_latitude"], r["venue_longitude"]) == ("32.051728", "34.761439")


@pytest.mark.parametrize(
    ("kwargs", "venue", "reason"),
    [
        ({"idVenue": "999"}, VENUE, "not_at_bloomfield"),
        ({"strPostponed": "yes"}, VENUE, "cancelled_or_postponed"),
        ({"strStatus": "FT"}, VENUE, "not_upcoming_status_FT"),
        ({"strTimestamp": "2026-12-01T18:30:00"}, VENUE, "stale_start_in_past"),
        ({"strTimestamp": None}, VENUE, "start_missing"),
        ({}, {"intCapacity": "0"}, "venue_capacity_unknown_or_small"),
    ],
)
def test_each_gate_rejects(kwargs, venue, reason):
    r = fb.evaluate_match(match(**kwargs), venue, now=NOW)
    assert r["prediction_eligible"] == "false" and reason in r["rejection_reasons"]


def test_only_bloomfield_matches_become_rows():
    rows = {}
    stats = fb.enrich_football(
        rows,
        [match(), match(idEvent="2", idVenue="1")],
        VENUE,
        now=NOW,
        new_row=lambda: {
            c: ""
            for c in __import__(
                "services.prediction_service.event_ingest", fromlist=["x"]
            ).CANDIDATE_COLUMNS
        },
    )
    assert list(rows) == ["fb-1"] and stats["football_at_bloomfield"] == 1
    assert rows["fb-1"]["source_url"].endswith("/event/1")
