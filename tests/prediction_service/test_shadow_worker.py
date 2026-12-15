from datetime import UTC, datetime, timedelta

import pytest

from services.prediction_service.serving import PredictionResult
from services.prediction_service.shadow_ledger import record_shadow_forecasts
from services.prediction_service.shadow_worker import (
    SHADOW_CADENCE_SECONDS,
    run_shadow_cycle,
    shadow_worker_health,
)
from services.shared.config import settings


class FakeResult:
    def __init__(self, value=True):
        self.value = value

    def scalar_one(self):
        return self.value

    def fetchall(self):
        return [("inserted",)]


class FakeTransaction:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return False


class FakeSession:
    def __init__(self, lock=True):
        self.lock = lock
        self.sql = []

    def begin(self):
        return FakeTransaction()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return False

    async def execute(self, statement, params=None):
        self.sql.append((str(statement), params))
        if "pg_try_advisory_xact_lock" in str(statement):
            return FakeResult(self.lock)
        return FakeResult()


class FakeSessionFactory:
    def __init__(self, session):
        self.session = session

    def __call__(self):
        return self.session


def _prediction(source="experimental_v1", version="1.0.0"):
    issue = datetime(2026, 12, 9, 12, tzinfo=UTC)
    return PredictionResult(
        lot_id="tlv_10",
        issued_at=issue,
        target_arrival_time=issue + timedelta(minutes=30),
        horizon_minutes=30,
        model_horizon_minutes=30,
        probability_available=0.7,
        status="experimental",
        model_version=version,
        source=source,
        validated_for_production=False,
    )


@pytest.mark.asyncio
async def test_shadow_ledger_persists_only_v1_and_is_idempotent():
    session = FakeSession()
    count = await record_shadow_forecasts(
        session,
        {
            "v1": _prediction(),
            "synthetic": _prediction("synthetic_fixture", "fixture-v1"),
        },
        feature_coverage={"tlv_10": {"current_occupancy": "AVAILABLE"}},
    )
    assert count == 1
    statement, params = session.sql[0]
    assert "ON CONFLICT" in statement
    assert len(params) == 1
    assert params[0]["model_id"] == "parking-availability-v1"
    assert params[0]["forecast_status"] == "issued"


@pytest.mark.asyncio
async def test_shadow_cycle_uses_advisory_lock_and_configured_cadence(monkeypatch):
    import services.prediction_service.shadow_worker as worker

    monkeypatch.setattr(settings, "PREDICTION_SHADOW_LEDGER_ENABLED", True)
    session = FakeSession(lock=True)
    seen = {}

    async def factory(_session, issue_at, horizons):
        seen["issue_at"] = issue_at
        seen["horizons"] = horizons
        return {}, {}

    async def record(_session, _results, *, feature_coverage):
        return 0

    async def evaluate(_session, *, now):
        return {"pending": 0, "matched": 0, "missing": 0, "invalid": 0}

    monkeypatch.setattr(worker, "record_shadow_forecasts", record)
    monkeypatch.setattr(worker, "evaluate_pending_forecasts", evaluate)
    result = await run_shadow_cycle(
        FakeSessionFactory(session),
        factory,
        now=datetime(2026, 12, 9, 12, tzinfo=UTC),
    )
    assert result["status"] == "success"
    assert "pg_try_advisory_xact_lock" in session.sql[0][0]
    assert seen["horizons"] == (10, 30, 60, 120, 180, 360, 720, 1440, 2880)
    assert SHADOW_CADENCE_SECONDS == 600
    assert shadow_worker_health()["production_probability_enabled"] is False


@pytest.mark.asyncio
async def test_shadow_cycle_skips_when_disabled_or_another_worker_holds_lock(monkeypatch):
    monkeypatch.setattr(settings, "PREDICTION_SHADOW_LEDGER_ENABLED", False)
    skipped = await run_shadow_cycle(FakeSessionFactory(FakeSession()), lambda *_: None)
    assert skipped["status"] == "disabled"

    monkeypatch.setattr(settings, "PREDICTION_SHADOW_LEDGER_ENABLED", True)
    session = FakeSession(lock=False)
    called = False

    async def factory(*_args):
        nonlocal called
        called = True
        return {}, {}

    busy = await run_shadow_cycle(FakeSessionFactory(session), factory)
    assert busy["status"] == "busy"
    assert called is False
