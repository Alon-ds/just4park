"""Tests for shadow prediction evaluation."""

from datetime import UTC, datetime, timedelta

from services.prediction_service.shadow import ShadowPrediction, ShadowStore


def _prediction(lot_id="lot-1", prob=0.8, status="AVAILABLE", hour=14, **kw):
    base = datetime(2026, 12, 7, hour, 0, tzinfo=UTC)
    defaults = {
        "lot_id": lot_id,
        "issued_at": base - timedelta(hours=1),
        "target_arrival": base,
        "horizon_minutes": 60,
        "model_version": "test-v1",
        "predicted_probability": prob,
        "predicted_status": status,
    }
    defaults.update(kw)
    return ShadowPrediction(**defaults)


class TestShadowStore:
    def test_record_and_evaluate_empty(self):
        store = ShadowStore()
        result = store.evaluate()
        assert result.total_predictions == 0

    def test_match_outcome(self):
        store = ShadowStore()
        store.record(_prediction())
        matched = store.match_outcome(
            "lot-1", datetime(2026, 12, 7, 14, 5, tzinfo=UTC), "AVAILABLE"
        )
        assert matched == 1

    def test_no_match_outside_tolerance(self):
        store = ShadowStore()
        store.record(_prediction())
        matched = store.match_outcome(
            "lot-1", datetime(2026, 12, 7, 15, 0, tzinfo=UTC), "AVAILABLE"
        )
        assert matched == 0

    def test_evaluation_accuracy(self):
        store = ShadowStore()
        store.record(_prediction(status="AVAILABLE"))
        store.record(_prediction(lot_id="lot-2", status="FULL", prob=0.1))
        store.match_outcome("lot-1", datetime(2026, 12, 7, 14, 0, tzinfo=UTC), "AVAILABLE")
        store.match_outcome("lot-2", datetime(2026, 12, 7, 14, 0, tzinfo=UTC), "FULL")
        result = store.evaluate()
        assert result.accuracy == 1.0
        assert result.matched_predictions == 2

    def test_unmatched_predictions_tracked(self):
        store = ShadowStore()
        store.record(_prediction())
        result = store.evaluate()
        assert result.unmatched_predictions == 1

    def test_brier_score_calculated(self):
        store = ShadowStore()
        store.record(_prediction(prob=0.9, status="AVAILABLE"))
        store.match_outcome("lot-1", datetime(2026, 12, 7, 14, 0, tzinfo=UTC), "AVAILABLE")
        result = store.evaluate()
        assert result.brier_score is not None
        assert result.brier_score < 0.05

    def test_no_fabricated_outcome(self):
        store = ShadowStore()
        store.record(_prediction())
        store.evaluate()
        preds = [p for p in store._predictions if p.actual_status is not None]
        assert len(preds) == 0


class TestBrierScoreCorrectness:
    """Task 131: Brier score must include both positive and negative outcomes."""

    def test_predicted_100_actual_full_brier_1(self):
        store = ShadowStore()
        store.record(_prediction(prob=1.0, status="AVAILABLE"))
        store.match_outcome("lot-1", datetime(2026, 12, 7, 14, 0, tzinfo=UTC), "FULL")
        result = store.evaluate()
        assert result.brier_score is not None
        assert abs(result.brier_score - 1.0) < 1e-9

    def test_predicted_0_actual_full_brier_0(self):
        store = ShadowStore()
        store.record(_prediction(prob=0.0, status="FULL"))
        store.match_outcome("lot-1", datetime(2026, 12, 7, 14, 0, tzinfo=UTC), "FULL")
        result = store.evaluate()
        assert result.brier_score is not None
        assert abs(result.brier_score - 0.0) < 1e-9

    def test_predicted_100_actual_available_brier_0(self):
        store = ShadowStore()
        store.record(_prediction(prob=1.0, status="AVAILABLE"))
        store.match_outcome("lot-1", datetime(2026, 12, 7, 14, 0, tzinfo=UTC), "AVAILABLE")
        result = store.evaluate()
        assert result.brier_score is not None
        assert abs(result.brier_score - 0.0) < 1e-9

    def test_predicted_0_actual_available_brier_1(self):
        store = ShadowStore()
        store.record(_prediction(prob=0.0, status="FULL"))
        store.match_outcome("lot-1", datetime(2026, 12, 7, 14, 0, tzinfo=UTC), "AVAILABLE")
        result = store.evaluate()
        assert result.brier_score is not None
        assert abs(result.brier_score - 1.0) < 1e-9

    def test_mixed_outcomes(self):
        store = ShadowStore()
        store.record(_prediction(lot_id="a", prob=0.9, status="AVAILABLE"))
        store.record(_prediction(lot_id="b", prob=0.1, status="FULL"))
        store.match_outcome("a", datetime(2026, 12, 7, 14, 0, tzinfo=UTC), "AVAILABLE")
        store.match_outcome("b", datetime(2026, 12, 7, 14, 0, tzinfo=UTC), "FULL")
        result = store.evaluate()
        assert result.brier_score is not None
        expected = ((1.0 - 0.9) ** 2 + (0.0 - 0.1) ** 2) / 2
        assert abs(result.brier_score - expected) < 1e-9

    def test_unknown_outcome_excluded_from_brier(self):
        store = ShadowStore()
        store.record(_prediction(prob=0.5, status="AVAILABLE"))
        store.match_outcome("lot-1", datetime(2026, 12, 7, 14, 0, tzinfo=UTC), "UNKNOWN")
        result = store.evaluate()
        assert result.brier_score is None

    def test_closed_outcome_excluded_from_brier(self):
        store = ShadowStore()
        store.record(_prediction(prob=0.5, status="AVAILABLE"))
        store.match_outcome("lot-1", datetime(2026, 12, 7, 14, 0, tzinfo=UTC), "CLOSED")
        result = store.evaluate()
        assert result.brier_score is None

    def test_null_probability_excluded_from_brier(self):
        store = ShadowStore()
        store.record(_prediction(prob=None, status="UNKNOWN"))
        store.match_outcome("lot-1", datetime(2026, 12, 7, 14, 0, tzinfo=UTC), "AVAILABLE")
        result = store.evaluate()
        assert result.brier_score is None
