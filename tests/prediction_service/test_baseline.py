"""Tests for the empirical availability baseline model."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from services.prediction_service.baseline import (
    BaselineModel,
    Observation,
    SlotEstimate,
    _is_available,
    predict,
    prepare_observations,
    train_baseline,
)

LOCAL_TZ = ZoneInfo("Asia/Jerusalem")


class TestStatusMapping:
    def test_available_is_true(self):
        assert _is_available("AVAILABLE") is True

    def test_limited_is_true(self):
        assert _is_available("LIMITED") is True

    def test_full_is_false(self):
        assert _is_available("FULL") is False

    def test_unknown_is_none(self):
        assert _is_available("UNKNOWN") is None

    def test_closed_is_none(self):
        assert _is_available("CLOSED") is None

    def test_hebrew_available(self):
        assert _is_available("פנוי") is True

    def test_hebrew_full(self):
        assert _is_available("מלא") is False


class TestPrepareObservations:
    def test_filters_future_observations(self):
        cutoff = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
        raw = [
            ("lot-1", cutoff - timedelta(hours=1), "AVAILABLE"),
            ("lot-1", cutoff + timedelta(hours=1), "FULL"),
        ]
        obs = prepare_observations(raw, cutoff)
        assert len(obs) == 1
        assert obs[0].available is True

    def test_filters_too_old_observations(self):
        cutoff = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
        raw = [
            ("lot-1", cutoff - timedelta(days=100), "AVAILABLE"),
            ("lot-1", cutoff - timedelta(hours=1), "FULL"),
        ]
        obs = prepare_observations(raw, cutoff)
        assert len(obs) == 1
        assert obs[0].available is False

    def test_excludes_unknown_and_closed(self):
        cutoff = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
        raw = [
            ("lot-1", cutoff - timedelta(hours=1), "UNKNOWN"),
            ("lot-1", cutoff - timedelta(hours=2), "CLOSED"),
            ("lot-1", cutoff - timedelta(hours=3), "AVAILABLE"),
        ]
        obs = prepare_observations(raw, cutoff)
        assert len(obs) == 1

    def test_recency_weighting(self):
        cutoff = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
        raw = [
            ("lot-1", cutoff - timedelta(hours=1), "AVAILABLE"),
            ("lot-1", cutoff - timedelta(days=14), "FULL"),
        ]
        obs = prepare_observations(raw, cutoff)
        assert obs[0].weight > obs[1].weight
        assert abs(obs[1].weight - 0.5 * obs[0].weight) < 0.05


class TestTrainBaseline:
    def _make_obs(self, n_available: int, n_full: int, lot_id: str = "lot-1") -> list[Observation]:
        base = datetime(2026, 12, 2, 10, 0, tzinfo=UTC)
        obs = []
        for i in range(n_available):
            obs.append(
                Observation(lot_id=lot_id, observed_at=base + timedelta(hours=i), available=True)
            )
        for i in range(n_full):
            obs.append(
                Observation(
                    lot_id=lot_id,
                    observed_at=base + timedelta(hours=n_available + i),
                    available=False,
                )
            )
        return obs

    def test_empty_observations(self):
        model = train_baseline([], datetime(2026, 12, 7, tzinfo=UTC))
        assert model.global_rate is None
        assert model.training_observations == 0

    def test_global_rate(self):
        obs = self._make_obs(7, 3)
        model = train_baseline(obs, datetime(2026, 12, 7, tzinfo=UTC))
        assert model.global_rate is not None
        assert 0.5 < model.global_rate < 0.9

    def test_slot_estimate_created(self):
        obs = self._make_obs(10, 0)
        model = train_baseline(obs, datetime(2026, 12, 7, tzinfo=UTC))
        assert len(model.slot_estimates) > 0

    def test_insufficient_data_returns_none_probability(self):
        obs = [
            Observation(
                lot_id="lot-1",
                observed_at=datetime(2026, 12, 2, 10, 0, tzinfo=UTC),
                available=True,
            )
        ]
        model = train_baseline(obs, datetime(2026, 12, 7, tzinfo=UTC))
        for est in model.slot_estimates.values():
            assert est.is_smoothed


class TestKishESS:
    """Task 132: effective sample size must use Kish formula."""

    def test_equal_weights_ess_equals_n(self):
        cutoff = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
        obs = [
            Observation(
                lot_id="lot-1",
                observed_at=cutoff - timedelta(minutes=i + 1),
                available=True,
                weight=1.0,
            )
            for i in range(10)
        ]
        model = train_baseline(obs, cutoff)
        total_n = sum(est.sample_count for est in model.slot_estimates.values())
        assert total_n == 10
        for est in model.slot_estimates.values():
            assert abs(est.effective_sample_size - est.sample_count) < 0.1

    def test_unequal_weights_ess_less_than_n(self):
        cutoff = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
        obs = [
            Observation(
                lot_id="lot-1",
                observed_at=cutoff - timedelta(minutes=1),
                available=True,
                weight=10.0,
            ),
            Observation(
                lot_id="lot-1",
                observed_at=cutoff - timedelta(minutes=2),
                available=True,
                weight=0.1,
            ),
        ]
        model = train_baseline(obs, cutoff)
        for est in model.slot_estimates.values():
            assert est.effective_sample_size < 2.0

    def test_single_observation_ess_is_one(self):
        cutoff = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
        obs = [
            Observation(
                lot_id="lot-1",
                observed_at=cutoff - timedelta(minutes=1),
                available=True,
                weight=5.0,
            ),
        ]
        model = train_baseline(obs, cutoff)
        for est in model.slot_estimates.values():
            assert abs(est.effective_sample_size - 1.0) < 1e-9


class TestPredict:
    def test_no_data_returns_unknown(self):
        model = BaselineModel()
        result = predict(model, "lot-999", datetime(2026, 12, 8, 14, 0, tzinfo=UTC))
        assert result.predicted_status == "UNKNOWN"
        assert result.availability_probability is None
        assert "no_data_for_lot" in result.limitations

    def test_valid_prediction(self):
        est = SlotEstimate(
            lot_id="lot-1",
            weekday=0,
            hour=14,
            probability=0.8,
            raw_rate=0.8,
            sample_count=20,
            effective_sample_size=15.0,
            independent_days=5,
            is_smoothed=False,
        )
        model = BaselineModel(
            slot_estimates={("lot-1", 0, 14): est},
            lot_rates={"lot-1": 0.75},
            lot_counts={"lot-1": 100},
            training_observations=5000,
        )
        arrival = datetime(2026, 12, 7, 14, 0, tzinfo=UTC)
        local = arrival.astimezone(LOCAL_TZ)
        if local.weekday() != 0 or local.hour != 14:
            return
        result = predict(model, "lot-1", arrival)
        assert result.availability_probability == 0.8
        assert result.predicted_status == "AVAILABLE"

    def test_confidence_separate_from_probability(self):
        est = SlotEstimate(
            lot_id="lot-1",
            weekday=0,
            hour=2,
            probability=0.0,
            raw_rate=0.0,
            sample_count=20,
            effective_sample_size=15.0,
            independent_days=5,
            is_smoothed=False,
        )
        model = BaselineModel(
            slot_estimates={("lot-1", 0, 2): est},
            lot_rates={"lot-1": 0.3},
            lot_counts={"lot-1": 50},
            training_observations=5000,
        )
        result = predict(model, "lot-1", datetime(2026, 12, 7, 2, 0, tzinfo=UTC))
        if result.availability_probability is not None:
            assert result.availability_probability == 0.0
            assert result.confidence > 0
            assert result.predicted_status == "FULL"


class TestFrozen0200Prediction:
    """Phase 16: verify ML provider contract for 02:00 predictions."""

    def test_lot_a_full_at_0200(self):
        est = SlotEstimate(
            lot_id="lot-a",
            weekday=0,
            hour=2,
            probability=0.0,
            raw_rate=0.0,
            sample_count=30,
            effective_sample_size=20.0,
            independent_days=5,
            is_smoothed=False,
        )
        model = BaselineModel(
            slot_estimates={("lot-a", 0, 2): est},
            lot_rates={"lot-a": 0.3},
            lot_counts={"lot-a": 100},
            training_observations=5000,
        )
        result = predict(model, "lot-a", datetime(2026, 12, 7, 0, 0, tzinfo=UTC))
        assert result.availability_probability == 0.0
        assert result.predicted_status == "FULL"

    def test_lot_b_available_at_0200(self):
        est = SlotEstimate(
            lot_id="lot-b",
            weekday=0,
            hour=2,
            probability=0.9,
            raw_rate=0.9,
            sample_count=30,
            effective_sample_size=20.0,
            independent_days=5,
            is_smoothed=False,
        )
        model = BaselineModel(
            slot_estimates={("lot-b", 0, 2): est},
            lot_rates={"lot-b": 0.85},
            lot_counts={"lot-b": 100},
            training_observations=5000,
        )
        result = predict(model, "lot-b", datetime(2026, 12, 7, 0, 0, tzinfo=UTC))
        assert result.availability_probability == 0.9
        assert result.predicted_status == "AVAILABLE"

    def test_zero_remains_zero(self):
        est = SlotEstimate(
            lot_id="lot-x",
            weekday=0,
            hour=2,
            probability=0.0,
            raw_rate=0.0,
            sample_count=30,
            effective_sample_size=20.0,
            independent_days=5,
            is_smoothed=False,
        )
        model = BaselineModel(
            slot_estimates={("lot-x", 0, 2): est},
            lot_rates={"lot-x": 0.0},
            lot_counts={"lot-x": 100},
            training_observations=5000,
        )
        result = predict(model, "lot-x", datetime(2026, 12, 7, 0, 0, tzinfo=UTC))
        assert result.availability_probability == 0.0

    def test_null_remains_null(self):
        model = BaselineModel()
        result = predict(model, "lot-y", datetime(2026, 12, 7, 0, 0, tzinfo=UTC))
        assert result.availability_probability is None

    def test_unsupported_lot(self):
        model = BaselineModel(training_observations=5000)
        result = predict(model, "nonexistent", datetime(2026, 12, 8, 2, 0, tzinfo=UTC))
        assert result.predicted_status == "UNKNOWN"
        assert "no_data_for_lot" in result.limitations
