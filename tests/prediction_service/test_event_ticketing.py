from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from services.prediction_service import event_ingest as ei
from services.prediction_service import event_ticketing as et

NOW = datetime(2026, 12, 29, 12, tzinfo=UTC)
LAT, LON = 32.0733, 34.7802
POINTS = [(LAT, LON, "הוברמן 3")]
MAPS = f"https://www.google.co.il/maps/dir//x/data=!4m8!1m5!1m1!1s0x1:0x2!2m2!1d{LON}!2d{LAT}!3e0"


def pres(pid=1, venue=140, when="2027-01-05T20:45+02:00", **kw):
    base = {
        "id": pid,
        "venueId": venue,
        "venueName": "היכל",
        "venueCity": "תל אביב",
        "featureName": "הופעה",
        "dateTimeFormatted": when,
        "durationInMinutes": 120,
        "doorsOpenDateTime": "19:30",
        "locationMapsUrl": MAPS,
        "private": 0,
        "soldout": 0,
        "specialMessage": None,
        "businessDate": "2027-01-05",
    }
    return {**base, **kw}


def run(p, capacity=11545, manual=None, points=POINTS):
    return et.evaluate_presentation(p, {"capacity": capacity}, points, manual or {}, now=NOW)


def test_large_venue_event_gets_start_end_coordinates_and_evidence():
    r = run(pres())
    assert r["prediction_eligible"] == "true" and r["rejection_reasons"] == ""
    assert r["event_start"] == "2027-01-05T20:45:00+02:00"
    assert r["event_end"] == "2027-01-05T22:45:00+02:00"
    assert (r["venue_latitude"], r["venue_longitude"]) == ("32.073300", "34.780200")
    assert r["venue_capacity"] == "11545" and "layer 527" in r["location_verification"]


@pytest.mark.parametrize(
    ("kwargs", "capacity", "reason"),
    [
        ({}, 0, "venue_capacity_unknown"),  # e.g. Bloomfield is listed with capacity 0
        ({}, 599, "not_relevant_venue_below_large_event_threshold"),
        ({"private": 1}, 5000, "private_event"),
        ({"when": "2027-01-05T00:00+02:00"}, 5000, "start_date_only"),
        ({"when": "2026-12-01T20:00+02:00"}, 5000, "stale_start_in_past"),
        ({"featureName": "בוטל הופעה"}, 5000, "cancelled_or_postponed"),
        ({"locationMapsUrl": None}, 5000, "no_verified_venue_coordinates"),
        (
            {"locationMapsUrl": MAPS.replace(str(LAT), "32.0800")},
            5000,
            "venue_point_not_at_official_address",
        ),
    ],
)
def test_each_gate_rejects(kwargs, capacity, reason):
    r = run(pres(**kwargs), capacity=capacity)
    assert r["prediction_eligible"] == "false" and reason in r["rejection_reasons"]


def test_owner_approved_coordinates_unlock_venues_without_a_map_link():
    p = pres(locationMapsUrl=None, venue=93)
    assert run(p)["prediction_eligible"] == "false"
    ok = run(p, manual={93: (32.0486, 34.7905, "https://example.org/source")})
    assert ok["prediction_eligible"] == "true" and "owner-approved" in ok["location_verification"]
    out_of_city = run(p, manual={93: (10.0, 10.0, "https://example.org")})
    assert "coordinates_out_of_bounds" in out_of_city["rejection_reasons"]


def test_refresh_adds_ticketing_rows_to_the_csv_that_builds_events_and_survives_outage(
    tmp_path: Path,
):
    body = b"\xff\xfe" + "rn;dt_event;title;NeighborhoodName;merhav;URL\n".encode("utf-16-le")
    body += "1;1999-01-01;x;n;m;http://x".encode("utf-16-le")
    addresses = {
        "features": [
            {
                "attributes": {
                    "id_ktovet": 1,
                    "t_ktovet_melea": "הוברמן 3",
                    "lat": LAT,
                    "lon": LON,
                    "date_import": "x",
                }
            }
        ]
    }

    def gis(url, params):
        return addresses if "/527" in url else {"features": []}

    def ticketing(path):
        if path == "venues":
            return [{"venueId": 140, "capacity": 11545}]
        return {"presentations": [pres(7), pres(8, venue=999, venueCity="חיפה")]}

    kw = {
        "directory": tmp_path,
        "fetch": lambda u: ei.FetchResult(body, 200, "x", None, None),
        "gis_fetch": gis,
        "large_venues": {},
    }

    def down(path):
        raise ConnectionError("down")

    s = ei.refresh_events(now=NOW, ticketing_fetch=ticketing, football_fetch=down, **kw)
    assert s["enrich_ticketing_in_tel_aviv"] == 1 and s["prediction_ready_events"] == 1
    (event,) = ei.load_event_plan(tmp_path / "events.csv")
    assert event.key == "kupat-7" and event.ends_at - event.starts_at == timedelta(minutes=120)
    assert event.attendance is None  # capacity is not attendance

    def down(path):
        raise ConnectionError("down")

    s2 = ei.refresh_events(
        now=NOW + timedelta(hours=6), ticketing_fetch=down, football_fetch=down, **kw
    )
    assert s2["prediction_ready_events"] == 1  # outage is not treated as cancellation
    (still,) = ei.load_event_plan(tmp_path / "events_history.csv")
    assert not still.cancelled
