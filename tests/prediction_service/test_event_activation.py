from datetime import UTC, datetime, timedelta

import pytest

from services.prediction_service.context import Event, aggregate_event_impact, event_activation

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


def test_event_aggregate_respects_issue_cutoff_and_unknown_coverage():
    issued = datetime(2026, 12, 9, 8, tzinfo=UTC)
    arrival = issued + timedelta(hours=2)
    future_known = Event("late", arrival, arrival, arrival + timedelta(hours=1), 32, 34)
    features = aggregate_event_impact(
        [future_known], issued_at=issued, arrival_at=arrival, lat=32, lon=34
    )
    assert features.event_active is None
    assert features.event_source_coverage == "unknown"
    assert features.active_event_count == 0


def test_event_aggregate_counts_overlaps_and_attendance_boundaries():
    issued = datetime(2026, 12, 9, 8, tzinfo=UTC)
    arrival = issued + timedelta(hours=2)
    events = [
        Event(
            "small",
            issued,
            arrival - timedelta(minutes=30),
            arrival + timedelta(minutes=30),
            32,
            34,
            attendance=8000,
        ),
        Event(
            "large",
            issued,
            arrival - timedelta(minutes=20),
            arrival + timedelta(minutes=20),
            32,
            34,
            attendance=8001,
        ),
    ]
    features = aggregate_event_impact(
        events,
        issued_at=issued,
        arrival_at=arrival,
        lat=32,
        lon=34,
        lot_capacity=120,
        source_coverage_verified=True,
    )
    assert features.event_active is True
    assert features.active_event_count == 2
    assert features.large_event_count == 1
    assert features.total_known_expected_attendance == 16001
    assert features.overlapping_event_count == 1
    assert features.affected_parking_capacity == 120
    assert features.event_source_coverage == "verified"


def test_event_aggregate_keeps_unknown_end_and_attendance_unknown():
    issued = datetime(2026, 12, 9, 8, tzinfo=UTC)
    arrival = issued + timedelta(hours=2)
    missing_end = Event("open", issued, arrival - timedelta(minutes=30), None, 32, 34)
    features = aggregate_event_impact(
        [missing_end],
        issued_at=issued,
        arrival_at=arrival,
        lat=32,
        lon=34,
        source_coverage_verified=True,
    )
    assert features.event_active is None
    assert features.active_event_count == 0
    assert features.unknown_attendance_event_count == 1
    assert features.event_source_coverage == "unknown"


def test_cancelled_and_missing_end_are_not_treated_as_active():
    cancelled = event(cancelled=True)
    missing_end = event(ends_at=None)
    assert event_activation(cancelled, BASE, 32, 34).activation == 0.0
    assert event_activation(missing_end, BASE, 32, 34).activation is None


def test_missing_end_still_has_known_ninety_minute_pre_event_window():
    starts = BASE + timedelta(minutes=30)
    missing_end = Event("pre", BASE - timedelta(hours=2), starts, None, 32, 34, attendance=8000)
    before_window = event_activation(missing_end, starts - timedelta(minutes=91), 32, 34)
    inside_window = event_activation(missing_end, starts - timedelta(minutes=90), 32, 34)
    during = event_activation(missing_end, starts, 32, 34)
    assert before_window.activation == 0.0
    assert inside_window.activation == 1.0
    assert during.activation is None


def test_aggregate_reports_pre_event_activation_when_end_time_is_unknown():
    issued = datetime(2026, 12, 9, 8, tzinfo=UTC)
    starts = issued + timedelta(hours=2)
    arrival = starts - timedelta(minutes=45)
    missing_end = Event("pre", issued, starts, None, 32, 34, attendance=7000)
    features = aggregate_event_impact(
        [missing_end],
        issued_at=issued,
        arrival_at=arrival,
        lat=32,
        lon=34,
        source_coverage_verified=True,
    )
    assert features.event_active is True
    assert features.active_event_count == 1
    assert features.event_phase == "pre"
    assert features.event_source_coverage == "verified"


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


# --- Two-hour fallback for events with a start time but no end time -------------------------------

FALLBACK_START = datetime(2026, 12, 9, 20, tzinfo=UTC)


def _aggregate(events, arrival, **kwargs):
    issued = FALLBACK_START - timedelta(days=1)
    return aggregate_event_impact(
        events,
        issued_at=issued,
        arrival_at=arrival,
        lat=32,
        lon=34,
        source_coverage_verified=True,
        **kwargs,
    )


def _open_event(**kwargs):
    return Event("open", FALLBACK_START - timedelta(days=2), FALLBACK_START, None, 32, 34, **kwargs)


def test_unknown_end_inside_estimated_window_stays_uncertain_not_confirmed():
    features = _aggregate([_open_event()], FALLBACK_START + timedelta(hours=1))
    assert features.active_event_count == 0
    assert features.event_active is None
    assert features.event_source_coverage == "unknown"
    assert features.affected_parking_capacity == 0


def test_unknown_end_exact_two_hour_boundary_is_expired():
    inside = event_activation(_open_event(), FALLBACK_START + timedelta(minutes=119), 32, 34)
    at_end = event_activation(_open_event(), FALLBACK_START + timedelta(hours=2), 32, 34)
    assert inside.activation is None
    assert at_end.activation == 0.0 or at_end.activation is None
    assert at_end.window_ends_at == FALLBACK_START + timedelta(hours=2)
    before = _aggregate([_open_event()], FALLBACK_START + timedelta(minutes=119, seconds=59))
    at = _aggregate([_open_event()], FALLBACK_START + timedelta(hours=2))
    assert before.event_active is None
    assert at.event_active is False  # expired: no longer uncertain-nearby
    assert at.minutes_since_event_end == 0.0


def test_unknown_end_after_two_hours_does_not_stay_open_ended():
    features = _aggregate([_open_event()], FALLBACK_START + timedelta(hours=5))
    assert features.event_active is False
    assert features.event_source_coverage == "verified"


def test_fallback_duration_is_configurable():
    arrival = FALLBACK_START + timedelta(minutes=45)
    assert _aggregate([_open_event()], arrival).event_active is None
    assert (
        _aggregate([_open_event()], arrival, unknown_end_fallback_minutes=30).event_active is False
    )
    assert event_activation(
        _open_event(), arrival, 32, 34, unknown_end_fallback_minutes=30
    ).window_ends_at == FALLBACK_START + timedelta(minutes=30)


def test_known_end_ignores_fallback_and_is_confirmed():
    known = Event(
        "k",
        FALLBACK_START - timedelta(days=2),
        FALLBACK_START,
        FALLBACK_START + timedelta(hours=1),
        32,
        34,
    )
    arrival = FALLBACK_START + timedelta(minutes=30)
    for minutes in (30, 120, 600):
        assert (
            _aggregate([known], arrival, unknown_end_fallback_minutes=minutes).event_active is True
        )
    tail = FALLBACK_START + timedelta(hours=1, minutes=59)  # inside known end + 60 min tail
    assert _aggregate([known], tail).event_active is True
    assert _aggregate([known], FALLBACK_START + timedelta(hours=2)).event_active is False


def test_cancelled_unknown_end_event_is_ignored():
    features = _aggregate([_open_event(cancelled=True)], FALLBACK_START + timedelta(hours=1))
    assert features.event_active is False
    assert features.event_source_coverage == "verified"


def test_missing_start_time_is_never_invented():
    no_start = Event("n", FALLBACK_START - timedelta(days=2), None, None, 32, 34)  # type: ignore[arg-type]
    features = _aggregate([no_start], FALLBACK_START + timedelta(hours=1))
    assert features.active_event_count == 0
    assert features.event_active is False


def test_unverified_source_event_with_estimated_end_never_confirmed():
    unverified = _open_event(source_coverage_verified=False)
    features = _aggregate([unverified], FALLBACK_START + timedelta(minutes=30))
    assert features.active_event_count == 0
    assert features.event_active is None
    assert event_activation(unverified, FALLBACK_START, 32, 34).activation is None
