from datetime import UTC, datetime, timedelta

import pytest

from services.prediction_service.context import Event, event_activation

BASE = datetime(2026, 12, 9, 18, tzinfo=UTC)


def event(
    *,
    attendees=None,
    starts_at=BASE,
    ends_at=BASE + timedelta(hours=1),
    cancelled=False,
    route=None,
):
    return Event(
        "evt", BASE - timedelta(days=1), starts_at, ends_at, 32.0, 34.0, cancelled, attendees, route
    )


@pytest.mark.parametrize(
    ("attendees", "distance", "radius", "uncertain"),
    [(8000, 1000, 1000, False), (8001, 2000, 2000, False), (None, 1000, 1000, True)],
)
def test_attendance_selects_radius_and_unknown_is_flagged(
    monkeypatch, attendees, distance, radius, uncertain
):
    monkeypatch.setattr("services.prediction_service.context.distance_m", lambda *a: distance)
    result = event_activation(event(attendees=attendees), BASE, 32, 34)
    assert result.activation == 1.0
    assert result.radius_m == radius
    assert result.attendance_uncertain is uncertain


@pytest.mark.parametrize(
    ("attendees", "distance", "expected"),
    [(8000, 1000, 1.0), (8000, 1000.01, 0.0), (8001, 2000, 1.0), (8001, 2000.01, 0.0)],
)
def test_spatial_boundary_is_inclusive(monkeypatch, attendees, distance, expected):
    monkeypatch.setattr("services.prediction_service.context.distance_m", lambda *a: distance)
    result = event_activation(event(attendees=attendees), BASE, 32, 34)
    assert result.activation == expected


def test_temporal_window_is_start_inclusive_and_end_exclusive():
    value = event()
    assert (
        event_activation(value, value.starts_at - timedelta(minutes=90), 32, 34).activation == 1.0
    )
    assert (
        event_activation(
            value, value.ends_at + timedelta(minutes=60) - timedelta(microseconds=1), 32, 34
        ).activation
        == 1.0
    )
    assert event_activation(value, value.ends_at + timedelta(minutes=60), 32, 34).activation == 0.0
    assert (
        event_activation(
            value, value.starts_at - timedelta(minutes=90, microseconds=1), 32, 34
        ).activation
        == 0.0
    )


def test_overlap_preserves_one_feature_per_event(monkeypatch):
    monkeypatch.setattr("services.prediction_service.context.distance_m", lambda *a: 10)
    first = event()
    second = Event("second", first.known_at, first.starts_at, first.ends_at, 32, 34, False, 5000)
    assert [event_activation(e, BASE, 32, 34).event_key for e in (first, second)] == [
        "evt",
        "second",
    ]


def test_cancelled_and_missing_end_are_not_treated_as_active():
    cancelled = event(cancelled=True)
    missing_end = event(ends_at=None)
    assert event_activation(cancelled, BASE, 32, 34).activation == 0.0
    assert event_activation(missing_end, BASE, 32, 34).activation is None


def test_future_known_event_and_unverified_coverage_are_unknown_or_inactive():
    value = event()
    future_known = Event(
        value.key, BASE + timedelta(minutes=1), value.starts_at, value.ends_at, 32, 34
    )
    unverified = Event(
        value.key,
        value.known_at,
        value.starts_at,
        value.ends_at,
        32,
        34,
        source_coverage_verified=False,
    )
    assert event_activation(future_known, BASE, 32, 34).activation == 0.0
    assert event_activation(unverified, BASE, 32, 34).activation is None


def test_timezone_midnight_and_route_distance(monkeypatch):
    from zoneinfo import ZoneInfo

    israel = ZoneInfo("Asia/Jerusalem")
    local_start = datetime(2026, 12, 10, 0, 30, tzinfo=israel)
    value = event(
        starts_at=local_start,
        ends_at=local_start + timedelta(hours=1),
        route=((32.0, 34.0), (32.0, 34.01)),
    )
    monkeypatch.setattr("services.prediction_service.context.distance_to_route_m", lambda *a: 1000)
    result = event_activation(value, local_start - timedelta(minutes=90), 32, 34.001)
    assert result.activation == 1.0
    assert result.distance_m == 1000
    assert result.window_starts_at == local_start - timedelta(minutes=90)
