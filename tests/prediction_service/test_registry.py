"""Tests for model registry lifecycle."""

from datetime import UTC, datetime

import pytest

from services.prediction_service.registry import ModelRecord, ModelRegistry, ModelStatus


def _make_record(**overrides) -> ModelRecord:
    defaults = {
        "model_id": "test-model-1",
        "model_version": "v1",
        "status": ModelStatus.experimental,
        "training_date": datetime(2026, 12, 7, tzinfo=UTC),
        "training_cutoff": datetime(2026, 12, 7, tzinfo=UTC),
        "dataset_version": "ds-001",
        "feature_schema_version": "fs-001",
        "supported_lots": ["lot-1", "lot-2"],
        "supported_horizons": [15, 30, 60],
    }
    defaults.update(overrides)
    return ModelRecord(**defaults)


class TestModelRegistry:
    def test_register_and_get(self):
        reg = ModelRegistry()
        record = _make_record()
        reg.register(record)
        assert reg.get("test-model-1") is not None

    def test_cannot_register_as_production(self):
        reg = ModelRegistry()
        with pytest.raises(ValueError, match="production"):
            reg.register(_make_record(status=ModelStatus.production))

    def test_promotion_lifecycle(self):
        reg = ModelRegistry()
        reg.register(
            _make_record(
                evaluation_results={
                    "training_days_covered": 30,
                    "weekday_types_covered": 7,
                    "hourly_coverage_fraction": 0.75,
                    "chronological_holdout": True,
                    "independent_review": True,
                },
                calibration_metadata={"calibration_verified": True},
            )
        )
        assert reg.promote("test-model-1", ModelStatus.trained)
        assert reg.promote("test-model-1", ModelStatus.shadow)
        assert reg.promote("test-model-1", ModelStatus.eligible)
        assert reg.promote("test-model-1", ModelStatus.approved)
        assert reg.promote("test-model-1", ModelStatus.production)
        assert reg.production_model() is not None

    def test_cannot_skip_lifecycle(self):
        reg = ModelRegistry()
        reg.register(_make_record())
        assert not reg.promote("test-model-1", ModelStatus.production)

    def test_rejection_from_any_stage(self):
        reg = ModelRegistry()
        reg.register(_make_record())
        reg.promote("test-model-1", ModelStatus.trained)
        assert reg.promote("test-model-1", ModelStatus.rejected)

    def test_checksum_generated(self):
        reg = ModelRegistry()
        record = _make_record()
        reg.register(record)
        assert record.artifact_checksum != ""

    def test_list_by_status(self):
        reg = ModelRegistry()
        reg.register(_make_record(model_id="m1"))
        reg.register(_make_record(model_id="m2"))
        reg.promote("m1", ModelStatus.trained)
        assert len(reg.list_by_status(ModelStatus.experimental)) == 1
        assert len(reg.list_by_status(ModelStatus.trained)) == 1

    def test_production_requires_evidence(self):
        reg = ModelRegistry()
        reg.register(_make_record())
        reg.promote("test-model-1", ModelStatus.trained)
        reg.promote("test-model-1", ModelStatus.shadow)
        reg.promote("test-model-1", ModelStatus.eligible)
        reg.promote("test-model-1", ModelStatus.approved)
        assert not reg.promote("test-model-1", ModelStatus.production)

    def test_production_with_full_evidence(self):
        reg = ModelRegistry()
        record = _make_record(
            evaluation_results={
                "training_days_covered": 30,
                "weekday_types_covered": 7,
                "hourly_coverage_fraction": 0.75,
                "chronological_holdout": True,
                "independent_review": True,
            },
            calibration_metadata={"calibration_verified": True},
        )
        reg.register(record)
        reg.promote("test-model-1", ModelStatus.trained)
        reg.promote("test-model-1", ModelStatus.shadow)
        reg.promote("test-model-1", ModelStatus.eligible)
        reg.promote("test-model-1", ModelStatus.approved)
        assert reg.promote("test-model-1", ModelStatus.production)

    def test_sequential_promotion_without_evidence_blocked(self):
        reg = ModelRegistry()
        reg.register(_make_record(evaluation_results={}, calibration_metadata={}))
        reg.promote("test-model-1", ModelStatus.trained)
        reg.promote("test-model-1", ModelStatus.shadow)
        reg.promote("test-model-1", ModelStatus.eligible)
        reg.promote("test-model-1", ModelStatus.approved)
        assert not reg.promote("test-model-1", ModelStatus.production)
        assert reg.production_model() is None
