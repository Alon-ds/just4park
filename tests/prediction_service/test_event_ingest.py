import csv
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from services.prediction_service import event_ingest as ei

HEADER = "rn;dt_event;title;NeighborhoodName;merhav;URL\n"
URL = "https://www.tel-aviv.gov.il/Pages/MainItemPage.aspx?WebID=w&ListID=D7EDBD99-5ed2&ItemID={}"


def blob(*rows: str) -> bytes:
    return b"\xff\xfe" + (HEADER + "\n".join(rows)).encode("utf-16-le")


def no_gis(url, params):
    raise ConnectionError("gis down")


def fake_fetch(body: bytes):
    return lambda url: ei.FetchResult(body, 200, "application/octet-stream", None, None)


NOW = datetime(2026, 12, 29, 12, tzinfo=UTC)


def test_parse_utf16_and_schema_guard():
    recs = ei.parse_source(blob(f'1;2026-12-30;"שלום";לב;מרחב;{URL.format(7)}'))
    assert recs[0].title == "שלום" and recs[0].event_date == date(2026, 12, 30)
    with pytest.raises(ValueError):
        ei.parse_source(("a;b\n1;2").encode("utf-16"))


def test_stable_key_ignores_row_number():
    a = ei.parse_source(blob(f"1;2026-12-30;x;n;m;{URL.format(7)}"))[0]
    b = ei.parse_source(blob(f"99;2026-12-30;x;n;m;{URL.format(7)}"))[0]
    assert ei.stable_event_key(a) == ei.stable_event_key(b) == "tlv-d7edbd99-7"


def off(path):
    raise ConnectionError("offline")


def empty_gis(url, params):
    return {"features": []}


def test_refresh_without_gis_evidence_keeps_everything_ineligible(tmp_path: Path):
    body = blob(
        f"1;2026-12-30;אירוע;n;m;{URL.format(1)}",
        f"2;2026-12-31;אירוע בוטל;n;m;{URL.format(2)}",
        f"3;2020-01-01;ישן;n;m;{URL.format(3)}",
    )
    s = ei.refresh_events(
        directory=tmp_path,
        now=NOW,
        fetch=fake_fetch(body),
        gis_fetch=empty_gis,
        ticketing_fetch=off,
        football_fetch=off,
    )
    assert s["records_downloaded"] == 3 and s["upcoming_candidates"] == 2
    assert s["accepted_prediction_eligible"] == 0 and s["prediction_ready_events"] == 0
    rows = list(csv.DictReader((tmp_path / "events.csv").open(encoding="utf-8")))
    assert rows == []  # events.csv holds eligible rows only
    rej = list(csv.DictReader((tmp_path / "rejected.csv").open(encoding="utf-8")))
    assert [r["prediction_eligible"] for r in rej] == ["false", "false"]
    assert rej[1]["cancelled"] == "true" and rej[0]["venue_latitude"] == ""
    assert list((tmp_path / "raw").glob("*.csv"))
    later = NOW + timedelta(hours=6)
    s2 = ei.refresh_events(
        directory=tmp_path,
        now=later,
        fetch=fake_fetch(body),
        gis_fetch=empty_gis,
        ticketing_fetch=off,
        football_fetch=off,
    )
    assert s2["new_or_changed_versions"] == 0


def test_source_failure_keeps_last_csv(tmp_path: Path):
    (tmp_path / "events.csv").write_text("keep")

    def boom(url):
        raise ConnectionError("down")

    assert ei.refresh_events(directory=tmp_path, fetch=boom)["event"] == "events_refresh_failed"
    assert (tmp_path / "events.csv").read_text() == "keep"
    assert ei.source_freshness(tmp_path)["fresh"] is False


def write_enriched(path: Path):
    cols = ei.EVENT_COLUMNS
    row = dict.fromkeys(cols, "")
    row.update(
        event_key="k",
        prediction_eligible="true",
        event_name="n",
        schedule_retrieved_at="2026-12-29T10:00:00+00:00",
        event_start="2026-12-30T18:00:00+02:00",
        venue_latitude="32.08",
        venue_longitude="34.78",
        cancelled="false",
        source_url="u",
    )
    unflagged = {**row, "event_key": "unflagged", "prediction_eligible": ""}
    naive = {**row, "event_key": "naive", "event_start": "2026-12-30T18:00:00"}
    off = {**row, "event_key": "off", "venue_latitude": "10"}
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, cols)
        w.writeheader()
        w.writerows([row, naive, off, unflagged])


def test_load_event_plan_validates_and_point_in_time(tmp_path: Path):
    p = tmp_path / "events.csv"
    write_enriched(p)
    events = ei.load_event_plan(p)
    assert [e.key for e in events] == ["k"]  # naive time and out-of-city coords rejected
    arrival = datetime(2026, 12, 30, 15, tzinfo=UTC)
    before = ei.event_context_for_lot(
        events,
        issued_at=datetime(2026, 12, 29, 9, tzinfo=UTC),
        arrival_at=arrival,
        lat=32.08,
        lon=34.78,
    )
    after = ei.event_context_for_lot(
        events,
        issued_at=datetime(2026, 12, 29, 11, tzinfo=UTC),
        arrival_at=arrival,
        lat=32.08,
        lon=34.78,
    )
    assert before["active_event_count"] == 0 and after["active_event_count"] == 1
    assert after["event_source_coverage"] == "unknown"  # never claims full coverage


RAW = sorted(Path("data/events/raw").glob("*.csv")) if Path("data/events/raw").exists() else []


@pytest.mark.skipif(not RAW, reason="no real municipal snapshot downloaded yet")
def test_real_snapshot_parses():
    recs = ei.parse_source(RAW[-1].read_bytes())
    assert len(recs) > 1000 and all(
        r.url.startswith("https://www.tel-aviv.gov.il") for r in recs[:50]
    )


def test_refresh_loop_runs_immediately_then_waits_for_the_configured_interval(
    tmp_path, monkeypatch
):
    import asyncio

    calls: list[str] = []
    sleeps: list[float] = []
    monkeypatch.setenv("EVENTS_REFRESH_INTERVAL_SECONDS", "10")  # below the 900 s floor
    monkeypatch.setattr(ei, "refresh_events", lambda **kw: calls.append("refresh") or {})

    async def fake_sleep(seconds):
        sleeps.append(seconds)
        raise asyncio.CancelledError

    monkeypatch.setattr(ei.asyncio, "sleep", fake_sleep)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(ei.run_forever(tmp_path))
    assert calls == ["refresh"] and 890 <= sleeps[0] <= 900
