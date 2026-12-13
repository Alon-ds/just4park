import importlib.util
from pathlib import Path

import pytest

MODULE = Path(__file__).parents[2] / "lambda" / "gis_collector" / "tariff_reconciliation.py"
SPEC = importlib.util.spec_from_file_location("tariff_reconciliation", MODULE)
assert SPEC and SPEC.loader
reconciliation = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(reconciliation)


def _record(day="20 NIS/hour"):
    return {
        "lot_id": "lot-1",
        "tariff_day": 20.0,
        "tariff_day_text": day,
        "tariff_day_window": "Sun-Thu 07:00-16:00",
        "tariff_night_text": "12 NIS/hour",
        "tariff_night": 12.0,
        "tariff_night_window": "Sun-Thu 16:00-07:00",
        "tariff_daily_text": None,
        "tariff_daily": None,
        "tariff_daily_window": None,
        "tariff_monthly_day_text": "300 NIS/month",
        "tariff_monthly_day_window": "weekdays",
        "tariff_monthly_night_text": None,
        "tariff_monthly_night_window": None,
        "tariff_notes": "Check signs",
        "source_imported_at": "2026-12-01T10:00:00Z",
    }


def _reconcile(record, previous):
    return reconciliation.build_monthly_tariff_changes(
        records=[record],
        previous_by_lot=previous,
        cycle_id="cycle-1",
        scheduled_at="2026-12-10T14:00:00+00:00",
        fetched_at="2026-12-10T14:01:00+00:00",
        refresh_month="2026-12",
    )


def test_monthly_reconciliation_emits_initial_tariff_snapshot_once() -> None:
    record = _record()
    first = _reconcile(record, {})
    replay = _reconcile(record, {})
    assert first == replay
    assert len(first) == 1
    assert first[0]["tariff"]["tariff_monthly_day_text"] == "300 NIS/month"
    assert first[0]["source_imported_at"] == "2026-12-01T10:00:00Z"
    assert reconciliation.monthly_snapshot_key("2026-12", "cycle-1") == (
        "analytics/gis-tariffs/year=2026/month=12/cycle_id=cycle-1.json.gz"
    )
    assert reconciliation.monthly_snapshot_bytes("2026-12", first) == (
        reconciliation.monthly_snapshot_bytes("2026-12", replay)
    )


def test_monthly_reconciliation_omits_unchanged_and_emits_changed_fingerprint() -> None:
    previous = {"lot-1": {"fingerprint": reconciliation.tariff_fingerprint(_record())}}
    assert _reconcile(_record(), previous) == []
    changed = _reconcile(_record("25 NIS/hour"), previous)
    assert len(changed) == 1
    assert changed[0]["fingerprint"] != previous["lot-1"]["fingerprint"]
    assert changed[0]["tariff"]["tariff_day_text"] == "25 NIS/hour"


def test_monthly_reconciliation_rejects_invalid_month_or_duplicate_lots() -> None:
    with pytest.raises(ValueError, match="YYYY-MM"):
        reconciliation.build_monthly_tariff_changes(
            records=[],
            previous_by_lot={},
            cycle_id="c",
            scheduled_at="2026-12-10",
            fetched_at="2026-12-10",
            refresh_month="202612",
        )
    with pytest.raises(ValueError, match="unique"):
        reconciliation.build_monthly_tariff_changes(
            records=[_record(), _record()],
            previous_by_lot={},
            cycle_id="c",
            scheduled_at="2026-12-10",
            fetched_at="2026-12-10",
            refresh_month="2026-12",
        )
