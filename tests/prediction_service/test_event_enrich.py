"""Reliability-gate tests: every rejection reason, tombstones, and "ineligible cannot move the
probability". The last test runs on the real municipal data written by a real refresh."""

import csv
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from services.prediction_service import event_ingest as ei
from services.prediction_service.context import event_pressure
from services.prediction_service.v1 import (
    HistoryEstimate,
    TransitionEstimate,
    predict_v1,
)

J = ZoneInfo("Asia/Jerusalem")
NOW = datetime(2026, 12, 29, 12, tzinfo=UTC)
LIST = "ListID=969f7de3-0ac9-4a30-88f0-2e1a7281f3d0"


def ms(dt: datetime) -> int:
    return int(dt.timestamp() * 1000)


def url(item: int) -> str:
    return f"https://www.tel-aviv.gov.il/Pages/MainItemPage.aspx?WebID=w&{LIST}&ItemID={item}"


START = datetime(2027, 1, 5, 19, 0, tzinfo=J)
IMPORT_MS = ms(NOW - timedelta(hours=2))
LAT, LON = 32.0800, 34.7800


def feature(
    item,
    *,
    title="הרצאה",
    loc="אבן גבירול 71",
    start=START,
    kind="אירועים בתוקף",
    x=LON,
    y=LAT,
    sitemap=None,
    imported=IMPORT_MS,
    start_ms=None,
):
    return {
        "attributes": {
            "OBJECTID": item,
            "type": kind,
            "title": title,
            "summary": "",
            "location": loc,
            "startdate": ms(start) if start_ms is None else start_ms,
            "sitemapurl": url(item) if sitemap is None else sitemap,
            "dateImport": imported,
        },
        "geometry": {"x": x, "y": y},
    }


ADDRESSES = [
    ("אבן גבירול 71", LAT, LON, 1),
    ("רחוב כפול 1", 32.0, 34.7, 2),
    ("רחוב כפול 1", 32.01, 34.7, 3),  # 1.1 km apart: ambiguous
]


def make_fetch(features):
    def fetch(url_, params):
        if "/527" in url_:
            return {
                "features": [
                    {
                        "attributes": {
                            "id_ktovet": i,
                            "t_ktovet_melea": a,
                            "lat": la,
                            "lon": lo,
                            "date_import": "x",
                        }
                    }
                    for a, la, lo, i in ADDRESSES
                ]
            }
        return {"features": features}

    return fetch


CSV_BODY = b"\xff\xfe" + "rn;dt_event;title;NeighborhoodName;merhav;URL\n".encode("utf-16-le")


LARGE = {"אבן גבירול 71": 1200, "רחוב כפול 1": 900}


def ticketing_off(path):
    raise ConnectionError("offline in tests")


def refresh(tmp: Path, features, now=NOW, large=None):
    body = CSV_BODY + "1;1999-01-01;x;n;m;http://x".encode("utf-16-le")
    return ei.refresh_events(
        directory=tmp,
        now=now,
        fetch=lambda u: ei.FetchResult(body, 200, "x", None, None),
        gis_fetch=make_fetch(features),
        large_venues=LARGE if large is None else large,
        ticketing_fetch=ticketing_off,
        football_fetch=ticketing_off,
    )


def rows_by_item(tmp: Path) -> dict[str, dict[str, str]]:
    rows = csv.DictReader((tmp / "candidates.csv").open(encoding="utf-8"))
    return {r["event_key"].rsplit("-", 1)[1]: r for r in rows}


def test_good_event_is_enriched_with_evidence(tmp_path):
    refresh(tmp_path, [feature(10)])
    row = rows_by_item(tmp_path)["10"]
    assert row["prediction_eligible"] == "true" and row["rejection_reasons"] == ""
    assert row["event_start"] == "2027-01-05T19:00:00+02:00" and row["event_end"] == ""
    assert (row["venue_latitude"], row["venue_longitude"]) == ("32.080000", "34.780000")
    assert "layer 410" in row["start_evidence"] and "layer 527 id=1" in row["location_verification"]
    (event,) = ei.load_event_plan(tmp_path / "events.csv")
    assert event.starts_at == START and event.ends_at is None and event.attendance is None


@pytest.mark.parametrize(
    ("item", "kwargs", "reason"),
    [
        (11, {"start_ms": -2209161600000}, "start_missing_sentinel"),
        (12, {"start": datetime(2027, 1, 5, 0, 0, tzinfo=J)}, "start_date_only"),
        (13, {"start": datetime(2026, 12, 29, 10, 0, tzinfo=J)}, "stale_start_in_past"),
        (14, {"title": "*נדחה* הרצאה"}, "cancelled_or_postponed"),
        (15, {"loc": "מקום שלא קיים 9"}, "location_unverified_no_official_address_match"),
        (16, {"x": LON + 0.01}, "geometry_disagrees_with_official_address"),
        (17, {"loc": "רחוב כפול 1", "x": 34.7, "y": 32.0}, "ambiguous_address"),
        (18, {"sitemap": ""}, "missing_event_identity"),
        (19, {"imported": ms(NOW - timedelta(days=10))}, "gis_layer_stale"),
    ],
)
def test_each_gate_rejects_and_keeps_audit_row(tmp_path, item, kwargs, reason):
    # a good record keeps layer freshness for the others unless the case is the stale layer
    extra = [] if item == 19 else [feature(99)]
    refresh(tmp_path, [feature(item, **kwargs), *extra])
    row = rows_by_item(tmp_path)[
        str(item)
        if item != 18
        else rows_by_item(tmp_path)
        and next(
            k
            for k, v in rows_by_item(tmp_path).items()
            if k.startswith("h")
            or "tlv-h" in v["event_key"]
            or v["rejection_reasons"].startswith("missing")
        )
    ]
    assert row["prediction_eligible"] == "false" and reason in row["rejection_reasons"]
    keys = {r.key for r in ei.load_event_plan(tmp_path / "events.csv")}
    assert row["event_key"] not in keys
    audit = (tmp_path / "rejected.csv").read_text(encoding="utf-8")
    assert row["event_key"] in audit


def test_notices_are_not_events_and_conflicting_duplicates_are_rejected(tmp_path):
    refresh(tmp_path, [feature(20, kind="הודעות בתוקף"), feature(21), feature(21, y=LAT + 0.0003)])
    rows = rows_by_item(tmp_path)
    assert "20" not in rows
    assert "contradictory_duplicate_records" in rows["21"]["rejection_reasons"]


def test_gis_outage_is_not_treated_as_no_events(tmp_path):
    refresh(tmp_path, [feature(10)])
    before = (tmp_path / "events.csv").read_text(encoding="utf-8")

    def down(u, p):
        raise ConnectionError("gis down")

    body = CSV_BODY + "1;1999-01-01;x;n;m;http://x".encode("utf-16-le")
    s = ei.refresh_events(
        directory=tmp_path,
        now=NOW + timedelta(hours=6),
        gis_fetch=down,
        football_fetch=ticketing_off,
        fetch=lambda u: ei.FetchResult(body, 200, "x", None, None),
    )
    assert s["event"] == "events_refresh_failed"
    assert (tmp_path / "events.csv").read_text(encoding="utf-8") == before


def test_event_later_cancelled_becomes_tombstone_without_rewriting_the_past(tmp_path):
    refresh(tmp_path, [feature(10)])
    later = NOW + timedelta(hours=6)
    refresh(tmp_path, [feature(10, title="*נדחה* הרצאה", imported=ms(later))], now=later)
    plan = ei.load_event_plan(tmp_path / "events_history.csv")
    assert [e.cancelled for e in sorted(plan, key=lambda e: e.known_at)] == [False, True]
    arrival = START + timedelta(minutes=10)
    before = event_pressure(plan, NOW + timedelta(hours=1), arrival, LAT, LON)
    after = event_pressure(plan, later + timedelta(hours=1), arrival, LAT, LON)
    assert before == 1.0 and after == 0.0  # old forecast unchanged, new one cancelled


def test_withdrawn_event_is_deactivated(tmp_path):
    refresh(tmp_path, [feature(10)])
    later = NOW + timedelta(hours=6)
    refresh(tmp_path, [feature(98, imported=ms(later))], now=later)
    plan = ei.load_event_plan(tmp_path / "events_history.csv")
    ten = sorted((e for e in plan if e.key.endswith("-10")), key=lambda e: e.known_at)
    assert [e.cancelled for e in ten] == [False, True]


def v1_inputs():
    issue = datetime(2027, 1, 5, 8, tzinfo=UTC)
    return {
        "historical": HistoryEstimate(
            0.8, 12, 4, 12, 1.0, 1, "manifest_declared_real_gis_training_candidates", issue
        ),
        "transition": TransitionEstimate(0.2514, 20, 4, 1, "FULL", 30),
        "issue_at": issue,
        "arrival_at": issue + timedelta(minutes=30),
        "current_status": "FULL",
        "current_source": "live",
        "current_observed_at": issue - timedelta(minutes=20),
        "current_fetched_at": issue - timedelta(minutes=2),
    }


def test_incomplete_and_unverified_events_cannot_change_probability_or_pressure(tmp_path):
    bad = [
        feature(31, start_ms=-2209161600000),
        feature(32, loc="לא קיים 1"),
        feature(33, title="בוטל"),
        feature(34, x=LON + 0.02),
        feature(35, start=datetime(2027, 1, 5, 0, 0, tzinfo=J)),
    ]
    refresh(tmp_path, bad)
    plan = ei.load_event_plan(tmp_path / "events.csv")
    assert plan == [] and ei.load_event_plan(tmp_path / "events_history.csv") == []
    inputs = v1_inputs()
    base = predict_v1(**inputs)
    ctx = ei.event_context_for_lot(
        plan, issued_at=inputs["issue_at"], arrival_at=inputs["arrival_at"], lat=LAT, lon=LON
    )
    assert event_pressure(plan, inputs["issue_at"], inputs["arrival_at"], LAT, LON) == 0
    assert ctx["event_active"] is None and ctx["event_source_coverage"] == "unknown"
    with_ctx = predict_v1(**inputs, context=ctx)
    assert with_ctx.base_probability == base.base_probability


def test_even_eligible_events_stay_research_only(tmp_path):
    refresh(tmp_path, [feature(10, start=datetime(2027, 1, 5, 11, 0, tzinfo=J))])
    plan = ei.load_event_plan(tmp_path / "events.csv")
    inputs = v1_inputs()
    ctx = ei.event_context_for_lot(
        plan, issued_at=inputs["issue_at"], arrival_at=inputs["arrival_at"], lat=LAT, lon=LON
    )
    assert ctx["event_active"] is True and ctx["active_event_count"] == 1
    assert (
        predict_v1(**inputs, context=ctx).base_probability == predict_v1(**inputs).base_probability
    )


REAL = Path("data/events/events.csv")


@pytest.mark.skipif(not REAL.exists(), reason="run the real refresh first")
def test_real_municipal_event_end_to_end():
    """Real source -> enrichment -> CSV -> Event -> activation -> V1 context (probability unchanged)."""
    from services.prediction_service.context import event_activation

    events = ei.load_event_plan(REAL)
    if not events:
        pytest.skip("real refresh produced no eligible events")
    soon = [
        e for e in events if e.starts_at - timedelta(hours=1) > e.known_at + timedelta(minutes=5)
    ]
    event = min(soon, key=lambda e: e.starts_at)
    issue = event.known_at + timedelta(minutes=5)
    arrival = event.starts_at - timedelta(minutes=30)
    act = event_activation(event, arrival, event.lat, event.lon)
    assert act.activation == 1.0 and act.distance_m == 0
    ctx = ei.event_context_for_lot(
        events, issued_at=issue, arrival_at=arrival, lat=event.lat, lon=event.lon
    )
    assert ctx["event_active"] is True and ctx["event_phase"] == "pre"
    before_known = ei.event_context_for_lot(
        events,
        issued_at=event.known_at - timedelta(seconds=1),
        arrival_at=arrival,
        lat=event.lat,
        lon=event.lon,
    )
    assert before_known["active_event_count"] == 0  # point-in-time
    inputs = {
        **v1_inputs(),
        "issue_at": issue,
        "arrival_at": arrival,
        "current_observed_at": issue - timedelta(minutes=20),
        "current_fetched_at": issue - timedelta(minutes=2),
    }
    assert (
        predict_v1(**inputs, context=ctx).base_probability == predict_v1(**inputs).base_probability
    )


def test_small_venue_events_are_not_relevant_and_stay_out_of_the_event_list(tmp_path):
    refresh(tmp_path, [feature(40)], large={})  # no approved large venue
    row = rows_by_item(tmp_path)["40"]
    assert row["prediction_eligible"] == "false"
    assert "not_relevant_venue_below_large_event_threshold" in row["rejection_reasons"]
    assert ei.load_event_plan(tmp_path / "events.csv") == []


def test_large_venue_event_is_listed_with_capacity_not_attendance(tmp_path):
    refresh(tmp_path, [feature(41)])
    row = rows_by_item(tmp_path)["41"]
    assert row["venue_capacity"] == "1200" and row["attendance"] == ""
    (event,) = ei.load_event_plan(tmp_path / "events.csv")
    assert event.attendance is None


def test_only_approved_sourced_venues_at_or_above_threshold_count(tmp_path):
    from services.prediction_service import event_enrich as en

    p = tmp_path / "v.csv"
    p.write_text(
        "address,venue_name,capacity,source_url,status,approved_by,approved_at\n"
        "A 1,a,1000,http://s,approved,me,2026\n"
        "B 2,b,599,http://s,approved,me,2026\n"
        "C 3,c,5000,,approved,me,2026\n"
        "D 4,d,5000,http://s,proposed,,\n",
        encoding="utf-8",
    )
    assert en.load_large_venues(p) == {"A 1": 1000}
    assert en.load_large_venues(tmp_path / "missing.csv") == {}
