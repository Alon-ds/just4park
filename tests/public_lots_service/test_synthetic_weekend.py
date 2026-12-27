import json
from datetime import UTC, datetime

import pytest

from services.public_lots_service.services import historical_s3_reader as reader
from services.public_lots_service.services.smart_fallback import choose_fallback
from services.public_lots_service.services.synthetic_weekend import (
    SYNTHETIC_SCHEMA,
    build_synthetic_weekend,
)
from services.shared.models import LotStatus


def _p(lot, weekday, minute, status):
    return {
        "lot_id": lot,
        "weekday": weekday,
        "minute_bucket": minute,
        "status": status,
        "status_counts": {status: 1},
        "unique_observations": 1,
        "distinct_dates": 1,
        "latest_evidence_timestamp": "2026-12-03T10:00:00+00:00",
    }


def _real():
    return {
        "schema": "historical_availability_aggregate_v1",
        "cutoff": "2026-12-03T13:35:25+00:00",
        "profiles": [_p("tlv_1", d, 600, "LIMITED") for d in range(4)],
    }


def test_covers_friday_to_sunday_and_is_marked_synthetic():
    art = build_synthetic_weekend(_real())
    assert art["schema"] == SYNTHETIC_SCHEMA and art["synthetic"] is True
    assert {p["weekday"] for p in art["profiles"]} == {4, 5, 6}
    assert all(p["synthetic"] is True and p["unique_observations"] == 0 for p in art["profiles"])


def test_sunday_copies_weekday_pattern_and_saturday_leans_available():
    art = build_synthetic_weekend(_real())
    by_day = {p["weekday"]: p["status"] for p in art["profiles"] if p["minute_bucket"] == 600}
    assert by_day[6] == "LIMITED"
    assert by_day[5] == "AVAILABLE"


def test_real_reader_rejects_synthetic_schema():
    assert build_synthetic_weekend(_real())["schema"] != "historical_availability_aggregate_v1"


def _write_synthetic(tmp_path):
    path = tmp_path / "synthetic.json"
    path.write_text(json.dumps(build_synthetic_weekend(_real())))
    return str(path)


@pytest.mark.asyncio
async def test_reader_uses_synthetic_file_only_when_real_has_no_evidence(monkeypatch, tmp_path):
    monkeypatch.setattr(reader.settings, "HISTORICAL_S3_AGGREGATE_ENABLED", False)
    monkeypatch.setattr(
        reader.settings, "SYNTHETIC_WEEKEND_AGGREGATE_PATH", _write_synthetic(tmp_path)
    )
    reader.reset_cache()
    sunday = datetime(2026, 12, 27, 10, 0, tzinfo=UTC)
    evidence = await reader.get_historical_evidence("tlv_1", sunday)
    assert evidence is not None and evidence.synthetic is True


@pytest.mark.asyncio
async def test_reader_ignores_synthetic_file_when_path_unset(monkeypatch):
    monkeypatch.setattr(reader.settings, "HISTORICAL_S3_AGGREGATE_ENABLED", False)
    monkeypatch.setattr(reader.settings, "SYNTHETIC_WEEKEND_AGGREGATE_PATH", "")
    reader.reset_cache()
    assert (
        await reader.get_historical_evidence("tlv_1", datetime(2026, 12, 27, 10, tzinfo=UTC))
        is None
    )


@pytest.mark.asyncio
async def test_reader_rejects_a_file_that_is_not_the_synthetic_schema(monkeypatch, tmp_path):
    path = tmp_path / "real.json"
    path.write_text(json.dumps({**_real(), "profiles": []}))
    monkeypatch.setattr(reader.settings, "HISTORICAL_S3_AGGREGATE_ENABLED", False)
    monkeypatch.setattr(reader.settings, "SYNTHETIC_WEEKEND_AGGREGATE_PATH", str(path))
    reader.reset_cache()
    assert (
        await reader.get_historical_evidence("tlv_1", datetime(2026, 12, 27, 10, tzinfo=UTC))
        is None
    )


def test_fallback_labels_synthetic_history_separately():
    now = datetime(2026, 12, 27, 10, tzinfo=UTC)
    result = choose_fallback(
        status=LotStatus.UNKNOWN,
        issue_at=now,
        target_at=now,
        observed_at=None,
        fetched_at=None,
        is_stale=False,
        historical_status=LotStatus.AVAILABLE,
        historical_observed_at=now,
        historical_synthetic=True,
    )
    assert result.source == "synthetic_history" and result.estimate_type == "synthetic_estimate"


def test_synthetic_path_is_refused_outside_dev():
    from services.shared.config import Settings, check_production_settings

    with pytest.raises(RuntimeError, match="SYNTHETIC_WEEKEND_AGGREGATE_PATH"):
        check_production_settings(
            Settings(
                ENV="prod",
                JWT_SECRET="x" * 64,
                INTERNAL_API_KEY="k" * 32,
                SYNTHETIC_WEEKEND_AGGREGATE_PATH="/tmp/x.json",
            )
        )


def test_lot_without_any_history_gets_a_regional_pattern_for_every_weekday():
    art = build_synthetic_weekend(_real(), lot_ids=["tlv_1", "tlv_new"])
    new = [p for p in art["profiles"] if p["lot_id"] == "tlv_new"]
    assert {p["weekday"] for p in new} == set(range(7))
    assert all(p["basis"] == "regional_pattern" and p["synthetic"] is True for p in new)
    own = [p for p in art["profiles"] if p["lot_id"] == "tlv_1"]
    assert {p["weekday"] for p in own} == {4, 5, 6}
    assert all(p["basis"] == "lot_pattern" for p in own)


def test_regional_pattern_is_the_majority_status_across_lots():
    real = _real()
    real["profiles"] += [_p("tlv_2", d, 600, "FULL") for d in range(4)] + [
        _p("tlv_3", d, 600, "FULL") for d in range(4)
    ]
    art = build_synthetic_weekend(real, lot_ids=["tlv_1", "tlv_2", "tlv_3", "tlv_new"])
    monday = [
        p
        for p in art["profiles"]
        if p["lot_id"] == "tlv_new" and p["weekday"] == 0 and p["minute_bucket"] == 600
    ]
    assert monday[0]["status"] == "FULL"


@pytest.mark.asyncio
async def test_synthetic_only_lookup_ignores_real_history(monkeypatch, tmp_path):
    monkeypatch.setattr(
        reader.settings, "SYNTHETIC_WEEKEND_AGGREGATE_PATH", _write_synthetic(tmp_path)
    )
    reader.reset_cache()
    ev = await reader.get_synthetic_evidence("tlv_1", datetime(2026, 12, 27, 10, tzinfo=UTC))
    assert ev is not None and ev.synthetic is True
    monkeypatch.setattr(reader.settings, "SYNTHETIC_WEEKEND_AGGREGATE_PATH", "")
    assert (
        await reader.get_synthetic_evidence("tlv_1", datetime(2026, 12, 27, 10, tzinfo=UTC)) is None
    )
