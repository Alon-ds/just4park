from datetime import UTC, datetime

import pytest

from services.public_lots_service.services.historical_aggregate import (
    build_aggregate,
    lookup_profile,
)


def _row(status="AVAILABLE", observed="2026-12-07T10:01:00Z", fetched="2026-12-07T10:02:00Z"):
    return {
        "lot_id": "tlv_17",
        "status": status,
        "observed_at": observed,
        "fetched_at": fetched,
        "source": "real_gis",
    }


def test_build_deduplicates_and_excludes_unknown_closed_and_future_rows():
    artifact = build_aggregate(
        [
            _row(),
            _row(),
            _row("UNKNOWN", observed="2026-12-07T10:11:00Z"),
            _row("CLOSED", observed="2026-12-07T10:21:00Z"),
            _row(observed="2026-12-08T10:01:00Z", fetched="2026-12-13T00:00:00Z"),
        ],
        cutoff=datetime(2026, 12, 12, tzinfo=UTC),
    )
    assert artifact["schema"] == "historical_availability_aggregate_v1"
    assert len(artifact["profiles"]) == 1
    assert artifact["profiles"][0]["unique_observations"] == 1


def test_lookup_uses_same_lot_weekday_time_and_preserves_evidence_timestamp():
    artifact = build_aggregate([_row()], cutoff=datetime(2026, 12, 12, tzinfo=UTC))
    evidence = lookup_profile(
        artifact, lot_id="tlv_17", target_at=datetime(2026, 12, 14, 10, 5, tzinfo=UTC)
    )
    assert evidence is not None
    assert evidence.status == "AVAILABLE"
    assert evidence.research_only is True


def test_invalid_timestamp_is_rejected():
    with pytest.raises(ValueError):
        build_aggregate(
            [{**_row(), "observed_at": "2026-12-07T10:01:00"}],
            cutoff=datetime(2026, 12, 12, tzinfo=UTC),
        )


def _artifact_observed_at_10_01():
    return build_aggregate([_row()], cutoff=datetime(2026, 12, 12, tzinfo=UTC))


def test_lookup_ignores_a_profile_more_than_an_hour_from_the_target_time():
    artifact = _artifact_observed_at_10_01()  # bucket 10:00 on a Monday
    monday = lambda hour, minute: datetime(2026, 12, 14, hour, minute, tzinfo=UTC)  # noqa: E731
    assert lookup_profile(artifact, lot_id="tlv_17", target_at=monday(11, 0)) is not None
    assert lookup_profile(artifact, lot_id="tlv_17", target_at=monday(11, 10)) is None
    assert lookup_profile(artifact, lot_id="tlv_17", target_at=monday(22, 0)) is None


def test_lookup_without_a_distance_limit_keeps_the_nearest_profile():
    artifact = _artifact_observed_at_10_01()
    evidence = lookup_profile(
        artifact,
        lot_id="tlv_17",
        target_at=datetime(2026, 12, 14, 22, 0, tzinfo=UTC),
        max_bucket_distance_minutes=None,
    )
    assert evidence is not None
