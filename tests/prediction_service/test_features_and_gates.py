"""Phase 8 tests: feature engineering, release gates, pipeline, staleness, cold-start."""

from datetime import UTC, datetime, timedelta

import httpx
import pytest

from services.prediction_service.features import (
    STALE_THRESHOLD_SECONDS,
    STATUS_TO_AVAILABLE,
    availability_from_attributes,
    build_feature_vector,
    cyclic_hour,
    freshness_seconds,
    is_future_observation,
    is_stale,
    parse_uniqueid,
)
from services.prediction_service.pipeline import (
    RawObservation,
    audit,
    deduplicate,
    eligible_lot_ids,
    validate_all,
)
from services.prediction_service.validation import (
    MIN_TRAINING_DAYS,
    MIN_WEEKDAY_TYPES,
    local_response,
    release_gate,
    validate_observation,
)

# ---------------------------------------------------------------------------
# Hebrew status → binary availability
# ---------------------------------------------------------------------------

HEBREW_AVAILABLE = [
    ("\u05e4\u05e0\u05d5\u05d9", True),  # vacant
    ("\u05de\u05e2\u05d8", True),  # limited but available
    ("\u05de\u05dc\u05d0", False),  # full
]


@pytest.mark.parametrize("status,expected", HEBREW_AVAILABLE)
def test_known_status_values_map_to_availability(status: str, expected: bool) -> None:
    assert availability_from_attributes({"status_chenyon": status}) == expected


@pytest.mark.parametrize(
    "status", ["\u05e4\u05e2\u05d9\u05dc", "\u05e1\u05d2\u05d5\u05e8", "", "UNKNOWN_VALUE"]
)
def test_excluded_statuses_return_none(status: str) -> None:
    result = availability_from_attributes({"status_chenyon": status})
    assert result is None, f"expected None for excluded status {status!r}"


def test_missing_status_key_returns_none() -> None:
    assert availability_from_attributes({}) is None


def test_no_numeric_occupancy_values_in_mapping() -> None:
    """M1: status mapping must not assign misleading numeric occupancy fractions."""
    for key, val in STATUS_TO_AVAILABLE.items():
        assert val is None or isinstance(val, bool), (
            f"STATUS_TO_AVAILABLE[{key!r}] = {val!r}; expected bool or None, "
            "not a numeric occupancy percentage"
        )


# ---------------------------------------------------------------------------
# UniqueId parsing — ZoneInfo DST-aware (I6)
# ---------------------------------------------------------------------------


def test_parse_uniqueid_valid() -> None:
    dt = parse_uniqueid("02/12/2026 18:03:05")
    assert dt is not None
    assert dt.year == 2026 and dt.month == 12 and dt.day == 2
    assert dt.hour == 18 and dt.minute == 3
    # Must be timezone-aware (Jerusalem — winter = UTC+2)
    assert dt.tzinfo is not None
    assert dt.utcoffset() == timedelta(hours=2)


def test_parse_uniqueid_summer_dst() -> None:
    """In summer (July), Jerusalem is UTC+3; ZoneInfo handles this automatically."""
    dt = parse_uniqueid("15/07/2026 15:00:00")
    assert dt is not None
    # July is DST — UTC+3
    assert dt.utcoffset() == timedelta(hours=3)


def test_parse_uniqueid_empty_or_null_returns_none() -> None:
    assert parse_uniqueid("") is None
    assert parse_uniqueid(None) is None


def test_parse_uniqueid_malformed_returns_none() -> None:
    assert parse_uniqueid("not-a-date") is None
    assert parse_uniqueid("2026-12-02T18:03:05") is None  # ISO, not GIS format


# ---------------------------------------------------------------------------
# Freshness and staleness
# ---------------------------------------------------------------------------

NOW = datetime(2026, 12, 2, 18, 10, 0, tzinfo=UTC)
FRESH_UID = "02/12/2026 20:08:00"  # UTC+2 → UTC 18:08 → ~2 min before NOW
STALE_UID = "02/12/2026 19:00:00"  # UTC+2 → UTC 17:00 → 70 min before NOW


def test_fresh_reading_is_not_stale() -> None:
    assert not is_stale({"UniqueId": FRESH_UID}, NOW)


def test_reading_older_than_threshold_is_stale() -> None:
    assert is_stale({"UniqueId": STALE_UID}, NOW)


def test_missing_uniqueid_is_stale() -> None:
    assert is_stale({}, NOW)
    assert is_stale({"UniqueId": None}, NOW)


def test_freshness_seconds_matches_expected() -> None:
    age = freshness_seconds({"UniqueId": FRESH_UID}, NOW)
    assert age is not None
    assert 100 < age < 200


def test_naive_now_treated_as_utc() -> None:
    naive_now = datetime(2026, 12, 2, 18, 10, 0)
    age_naive = freshness_seconds({"UniqueId": FRESH_UID}, naive_now)
    age_aware = freshness_seconds({"UniqueId": FRESH_UID}, NOW)
    assert age_naive is not None and age_aware is not None
    assert abs(age_naive - age_aware) < 1


def test_stale_threshold_constant_is_accessible() -> None:
    assert STALE_THRESHOLD_SECONDS == 600


# ---------------------------------------------------------------------------
# Future observation rejection (M3)
# ---------------------------------------------------------------------------


def test_is_future_observation_rejects_future() -> None:
    now = datetime(2026, 12, 2, 18, 0, tzinfo=UTC)
    future = datetime(2026, 12, 2, 19, 0, tzinfo=UTC)
    assert is_future_observation(future, now)


def test_is_future_observation_accepts_past() -> None:
    now = datetime(2026, 12, 2, 18, 0, tzinfo=UTC)
    past = datetime(2026, 12, 2, 17, 0, tzinfo=UTC)
    assert not is_future_observation(past, now)


def test_validate_observation_rejects_future_timestamp() -> None:
    future = datetime.now(UTC) + timedelta(hours=1)
    errors = validate_observation("tlv_123", future, "AVAILABLE")
    assert any("future" in e for e in errors), f"expected future-rejection error, got: {errors}"


def test_validate_observation_accepts_past_timestamp() -> None:
    past = datetime.now(UTC) - timedelta(minutes=5)
    errors = validate_observation("tlv_123", past, "AVAILABLE")
    assert errors == []


def test_validate_all_uses_supplied_reference_time() -> None:
    reference = datetime(2026, 12, 2, 18, 0, tzinfo=UTC)
    observation = RawObservation("tlv_123", reference + timedelta(minutes=1), "AVAILABLE")
    valid, errors = validate_all([observation], now=reference)
    assert valid == []
    assert any("future" in error for error in errors)


def test_deduplicate_collapses_conflicting_provider_rows() -> None:
    observed_at = datetime(2026, 12, 2, 17, 0, tzinfo=UTC)
    rows = [
        RawObservation(
            "tlv_123", observed_at, "AVAILABLE", gis_timestamp="provider-1", fetched_at=observed_at
        ),
        RawObservation(
            "tlv_123", observed_at, "FULL", gis_timestamp="provider-1", fetched_at=observed_at
        ),
    ]
    assert deduplicate(rows) == []
    assert deduplicate(list(reversed(rows))) == []


def test_audit_reports_conflicting_provider_rows() -> None:
    observed_at = datetime(2026, 12, 2, 17, 0, tzinfo=UTC)
    rows = [
        RawObservation(
            "tlv_123", observed_at, "AVAILABLE", gis_timestamp="provider-1", fetched_at=observed_at
        ),
        RawObservation(
            "tlv_123", observed_at, "FULL", gis_timestamp="provider-1", fetched_at=observed_at
        ),
    ]
    report = audit(rows, now=datetime(2026, 12, 2, 18, 0, tzinfo=UTC))
    assert report.duplicate_observations == 1
    assert report.conflicting_observations == 1
    assert report.valid_availability_observations == 0


def test_audit_excludes_observation_fetched_after_cutoff() -> None:
    observed_at = datetime(2026, 12, 2, 17, 0, tzinfo=UTC)
    cutoff = datetime(2026, 12, 2, 18, 0, tzinfo=UTC)
    rows = [
        RawObservation(
            "tlv_123", observed_at, "AVAILABLE", fetched_at=cutoff + timedelta(seconds=1)
        )
    ]

    report = audit(rows, now=cutoff)

    assert report.unique_observations == 0
    assert report.valid_availability_observations == 0
    assert report.rejected_invalid == 1


def test_audit_requires_fetch_timestamp_for_point_in_time_eligibility() -> None:
    cutoff = datetime(2026, 12, 2, 18, 0, tzinfo=UTC)
    row = RawObservation("tlv_123", cutoff - timedelta(minutes=1), "AVAILABLE")

    report = audit([row], now=cutoff)

    assert report.unique_observations == 0
    assert report.rejected_invalid == 1


def test_validate_observation_rejects_empty_lot_id() -> None:
    past = datetime.now(UTC) - timedelta(minutes=1)
    errors = validate_observation("", past, "AVAILABLE")
    assert any("lot_id" in e for e in errors)


@pytest.mark.parametrize(
    "status",
    [
        "AVAILABLE",
        "LIMITED",
        "FULL",
        "CLOSED",
        "UNKNOWN",
        "\u05e4\u05e0\u05d5\u05d9",
        "\u05de\u05e2\u05d8",
        "\u05de\u05dc\u05d0",
        "\u05e1\u05d2\u05d5\u05e8",
        "\u05e4\u05e2\u05d9\u05dc",
    ],
)
def test_validate_observation_accepts_all_known_statuses(status: str) -> None:
    past = datetime.now(UTC) - timedelta(minutes=1)
    errors = validate_observation("tlv_1", past, status)
    assert errors == [], f"expected no errors for valid status {status!r}, got: {errors}"


def test_validate_observation_rejects_unknown_status() -> None:
    past = datetime.now(UTC) - timedelta(minutes=1)
    errors = validate_observation("tlv_1", past, "BOGUS_STATUS")
    assert any("invalid" in e for e in errors)


def test_validate_observation_accepts_explicit_now_parameter() -> None:
    reference = datetime(2026, 6, 15, 12, 0, tzinfo=UTC)
    past = reference - timedelta(minutes=10)
    future = reference + timedelta(minutes=10)
    assert validate_observation("tlv_1", past, "AVAILABLE", now=reference) == []
    errors = validate_observation("tlv_1", future, "AVAILABLE", now=reference)
    assert any("future" in e for e in errors)


# ---------------------------------------------------------------------------
# Cyclic hour encoding
# ---------------------------------------------------------------------------


def test_cyclic_hour_midnight_and_noon_are_antipodal() -> None:
    s0, c0 = cyclic_hour(0)
    s12, c12 = cyclic_hour(12)
    assert abs(s0) < 1e-9 and abs(c0 - 1.0) < 1e-9
    assert abs(s12) < 1e-9 and abs(c12 + 1.0) < 1e-9


def test_cyclic_hour_6_and_18_are_opposite_signs() -> None:
    _, c6 = cyclic_hour(6)
    _, c18 = cyclic_hour(18)
    assert c6 > 0 and c18 < 0


# ---------------------------------------------------------------------------
# build_feature_vector — binary label, no occupancy float
# ---------------------------------------------------------------------------

FRESH_ATTRS = {"status_chenyon": "\u05e4\u05e0\u05d5\u05d9", "UniqueId": FRESH_UID}
STALE_ATTRS = {"status_chenyon": "\u05e4\u05e0\u05d5\u05d9", "UniqueId": STALE_UID}
UNKNOWN_ATTRS = {"status_chenyon": "\u05e4\u05e2\u05d9\u05dc", "UniqueId": FRESH_UID}


def test_build_returns_none_for_stale_data() -> None:
    assert build_feature_vector(STALE_ATTRS, 1, 0.0, 0.0, 0.0, "office", NOW) is None


def test_build_returns_none_for_unknown_status() -> None:
    assert build_feature_vector(UNKNOWN_ATTRS, 1, 0.0, 0.0, 0.0, "office", NOW) is None


def test_build_returns_full_feature_set_for_fresh_known_data() -> None:
    result = build_feature_vector(FRESH_ATTRS, 2, 0.0, 0.5, 0.2, "nightlife", NOW)
    assert result is not None
    expected_keys = {
        "hour_sin",
        "hour_cos",
        "hour",
        "weekday",
        "nightlife",
        "office",
        "culture",
        "holiday",
        "event",
        "closure",
        "neighbor_pressure",
        "available",
    }
    assert set(result.keys()) == expected_keys


def test_build_no_occupancy_key_in_feature_vector() -> None:
    """M1: feature vector must not contain 'occupancy' — it is a categorical label, not measured."""
    result = build_feature_vector(FRESH_ATTRS, 0, 0.0, 0.0, 0.0, "office", NOW)
    assert result is not None
    assert "occupancy" not in result, "must not expose misleading occupancy float"


def test_build_available_lot_has_label_1() -> None:
    result = build_feature_vector(FRESH_ATTRS, 0, 0.0, 0.0, 0.0, "office", NOW)
    assert result is not None
    assert result["available"] == 1.0


def test_build_full_lot_has_label_0() -> None:
    full_attrs = {"status_chenyon": "\u05de\u05dc\u05d0", "UniqueId": FRESH_UID}
    result = build_feature_vector(full_attrs, 0, 0.0, 0.0, 0.0, "office", NOW)
    assert result is not None
    assert result["available"] == 0.0


def test_build_closed_lot_returns_none() -> None:
    closed_attrs = {"status_chenyon": "\u05e1\u05d2\u05d5\u05e8", "UniqueId": FRESH_UID}
    assert build_feature_vector(closed_attrs, 0, 0.0, 0.0, 0.0, "office", NOW) is None


def test_build_lot_zone_flags_are_mutually_exclusive() -> None:
    for zone in ("nightlife", "office", "culture"):
        result = build_feature_vector(FRESH_ATTRS, 0, 0.0, 0.0, 0.0, zone, NOW)
        assert result is not None
        assert result[zone] == 1.0
        for other in ("nightlife", "office", "culture"):
            if other != zone:
                assert result[other] == 0.0


def test_build_includes_integer_hour() -> None:
    """B3: integer hour must be present to avoid float-join hazard in seasonal mean."""
    result = build_feature_vector(FRESH_ATTRS, 0, 0.0, 0.0, 0.0, "office", NOW)
    assert result is not None
    assert "hour" in result
    assert result["hour"] == float(NOW.hour)


# ---------------------------------------------------------------------------
# Pipeline: deduplication and eligibility (I1, B1)
# ---------------------------------------------------------------------------

_T0 = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
_T1 = datetime(2026, 12, 1, 10, 30, tzinfo=UTC)


def _obs(lot: str, t: datetime, status: str = "AVAILABLE") -> RawObservation:
    return RawObservation(lot_id=lot, observed_at=t, status=status, fetched_at=t)


def test_deduplicate_removes_exact_duplicates() -> None:
    obs = [_obs("a", _T0), _obs("a", _T0), _obs("a", _T1)]
    result = deduplicate(obs)
    assert len(result) == 2


def test_deduplicate_preserves_original_list() -> None:
    obs = [_obs("a", _T0), _obs("a", _T0)]
    orig_len = len(obs)
    deduplicate(obs)
    assert len(obs) == orig_len, "deduplicate must not mutate the input"


def test_eligible_lot_ids_excludes_always_unknown() -> None:
    obs = [_obs("known", _T0, "AVAILABLE"), _obs("unknown", _T0, "UNKNOWN")]
    eligible = eligible_lot_ids(obs)
    assert "known" in eligible
    assert "unknown" not in eligible


def test_eligible_lot_ids_dynamic_not_hardcoded() -> None:
    """B1: eligibility must be computed from data, not hardcoded."""
    obs = [_obs(f"lot_{i}", _T0, "AVAILABLE") for i in range(50)]
    obs += [_obs(f"unknown_{i}", _T0, "UNKNOWN") for i in range(50)]
    eligible = eligible_lot_ids(obs)
    assert len(eligible) == 50
    assert all(lot.startswith("lot_") for lot in eligible)


def test_validate_all_rejects_future_observations() -> None:
    past = _obs("a", _T0, "AVAILABLE")
    future = _obs("b", datetime.now(UTC) + timedelta(hours=1), "AVAILABLE")
    valid, errors = validate_all([past, future])
    assert len(valid) == 1 and valid[0].lot_id == "a"
    assert any("future" in e for e in errors)


def test_audit_computes_all_fields() -> None:
    obs = [
        _obs("a", _T0, "AVAILABLE"),
        _obs("a", _T0, "AVAILABLE"),  # duplicate
        _obs("b", _T1, "UNKNOWN"),
    ]
    report = audit(obs)
    assert report.total_snapshots == 3
    assert report.unique_observations == 2
    assert report.duplicate_observations == 1
    assert report.eligible_lots == 1
    assert report.permanently_unknown_lots == 1
    assert report.valid_availability_observations == 1


def test_audit_empty_input() -> None:
    report = audit([])
    assert report.total_snapshots == 0
    assert report.errors


# ---------------------------------------------------------------------------
# Release gate enforcement (all 8 conditions)
# ---------------------------------------------------------------------------

GOOD_REPORT = {
    "synthetic_only": False,
    "chronological_holdout": True,
    "independent_review": True,
    "baseline_improvement": 0.20,
    "calibration_verified": True,
    "training_weekdays_covered": MIN_WEEKDAY_TYPES,
    "training_days_covered": MIN_TRAINING_DAYS,
    "hourly_coverage_fraction": 0.75,
}


def test_release_gate_passes_complete_good_report() -> None:
    assert release_gate(GOOD_REPORT)


def test_release_gate_requires_all_conditions() -> None:
    for key, bad_value in [
        ("synthetic_only", True),
        ("synthetic_only", None),
        ("chronological_holdout", False),
        ("independent_review", False),
        ("baseline_improvement", 0.14),
        ("calibration_verified", False),
        ("training_weekdays_covered", MIN_WEEKDAY_TYPES - 1),
        ("training_days_covered", MIN_TRAINING_DAYS - 1),  # 27 days is not enough
        ("hourly_coverage_fraction", 0.69),
    ]:
        bad = {**GOOD_REPORT, key: bad_value}
        assert not release_gate(bad), f"gate should block when {key}={bad_value!r}"


def test_release_gate_blocks_empty_report() -> None:
    assert not release_gate({})


def test_release_gate_blocks_synthetic_only() -> None:
    assert not release_gate({"synthetic_only": True})


def test_release_gate_minimum_15_pct_improvement() -> None:
    report = {**GOOD_REPORT, "baseline_improvement": 0.15}
    assert release_gate(report)


def test_release_gate_min_28_days() -> None:
    """M2: 4 weeks (28 days) minimum."""
    assert not release_gate({**GOOD_REPORT, "training_days_covered": 27})
    assert release_gate({**GOOD_REPORT, "training_days_covered": 28})


def test_release_gate_min_7_weekday_types() -> None:
    assert not release_gate({**GOOD_REPORT, "training_weekdays_covered": 3})
    assert release_gate({**GOOD_REPORT, "training_weekdays_covered": 7})


def test_release_gate_min_hourly_coverage() -> None:
    """M6: 70% slot coverage required."""
    assert not release_gate({**GOOD_REPORT, "hourly_coverage_fraction": 0.699})
    assert release_gate({**GOOD_REPORT, "hourly_coverage_fraction": 0.700})


# ---------------------------------------------------------------------------
# local_response API contract
# ---------------------------------------------------------------------------


def test_local_response_always_returns_required_keys() -> None:
    for report in [{}, {"synthetic_only": True}]:
        resp = local_response(report)
        assert "status" in resp
        assert "availability_probability" in resp
        assert "occupancy_percent" in resp


def test_local_response_null_when_blocked() -> None:
    resp = local_response({})
    assert resp["availability_probability"] is None
    assert resp["occupancy_percent"] is None
    assert resp["status"] == "experimental"


def test_local_response_eligible_when_gate_open() -> None:
    resp = local_response(GOOD_REPORT)
    assert resp["status"] == "eligible_for_review"


# ---------------------------------------------------------------------------
# Temporal leakage guard
# ---------------------------------------------------------------------------


def test_event_pressure_excludes_future_known_events() -> None:
    from services.prediction_service.context import Event, event_pressure

    now = datetime(2026, 12, 2, 18, 0, 0, tzinfo=UTC)
    arrival = now + timedelta(hours=1)
    present_event = Event("e1", now, now, arrival, 32.08, 34.78)
    future_known = Event("e2", arrival, now, arrival, 32.08, 34.78)
    pressure_both = event_pressure([present_event, future_known], now, arrival, 32.08, 34.78)
    assert pressure_both > 0
    pressure_future_only = event_pressure([future_known], now, arrival, 32.08, 34.78)
    assert pressure_future_only == 0.0


def test_event_pressure_handles_none_ends_at() -> None:
    """context.py: open-ended events (ends_at=None) must not raise TypeError."""
    from services.prediction_service.context import Event, event_pressure

    now = datetime(2026, 12, 2, 18, 0, 0, tzinfo=UTC)
    arrival = now + timedelta(hours=1)
    open_event = Event("e1", now, now, None, 32.08, 34.78)  # type: ignore[arg-type]
    # Should not raise
    pressure = event_pressure([open_event], now, arrival, 32.08, 34.78)
    assert pressure >= 0.0


# ---------------------------------------------------------------------------
# Provider outage handling
# ---------------------------------------------------------------------------


def test_collector_raises_on_http_error() -> None:
    from services.prediction_service.collector import fetch_sample
    from services.prediction_service.sources import SOURCES

    with httpx.Client(
        transport=httpx.MockTransport(lambda _: httpx.Response(503, text="down"))
    ) as client:
        with pytest.raises(httpx.HTTPStatusError):
            fetch_sample(client, SOURCES[0], 2027)


def test_collector_probe_all_records_error_per_source() -> None:
    from services.prediction_service.collector import probe_all

    with httpx.Client(
        transport=httpx.MockTransport(lambda _: httpx.Response(503, text="down"))
    ) as client:
        results = probe_all(client, 2027)
    assert len(results) > 0
    for r in results:
        assert r.get("status") == "unverified" or "error_type" in r


# ---------------------------------------------------------------------------
# Migration revision guard (C2)
# ---------------------------------------------------------------------------


def test_prediction_migration_chains_onto_production_head() -> None:
    from pathlib import Path

    migration_file = Path("alembic/versions/b8d7e4f90123_prediction_foundation.py")
    if not migration_file.exists():
        pytest.skip("migration file not found")
    content = migration_file.read_text()
    assert 'down_revision = "a7c6d3e9f012"' in content
    assert "prediction" in content


def test_prediction_migration_downgrade_uses_fk_safe_order_without_cascade() -> None:
    """C2: downgrade uses reverse FK order without destructive CASCADE."""
    from pathlib import Path

    migration_file = Path("alembic/versions/b8d7e4f90123_prediction_foundation.py")
    if not migration_file.exists():
        pytest.skip("migration file not found")
    content = migration_file.read_text()
    downgrade = content.split("def downgrade()", 1)[1]
    assert "CASCADE" not in downgrade
    assert downgrade.index("DROP TABLE prediction.events") < downgrade.index(
        "DROP TABLE prediction.raw_records"
    )


# ---------------------------------------------------------------------------
# M4: synthetic benchmark cannot activate release gate
# ---------------------------------------------------------------------------


def test_tournament_result_is_marked_synthetic() -> None:
    """M4: tournament() must always return synthetic_only=True."""
    from services.prediction_service.research import generate, tournament

    data = generate(seed=1, days=120)
    result = tournament(data)
    assert result.get("synthetic_only") is True, (
        "M4: tournament() result must be marked synthetic_only=True — "
        "it must NEVER activate the production release gate"
    )


def test_synthetic_result_cannot_pass_release_gate() -> None:
    from services.prediction_service.research import generate, tournament

    data = generate(seed=1, days=120)
    result = tournament(data)
    assert not release_gate(result), "synthetic benchmark must never pass release_gate()"
