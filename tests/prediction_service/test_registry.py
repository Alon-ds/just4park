import hashlib
import json
from datetime import UTC, datetime, timedelta

import pytest

from services.prediction_service.evaluation import match_outcome
from services.prediction_service.evaluation import evaluate_breakdowns, evaluate_horizon_rows
from services.prediction_service.registry import (
    load_trusted_json_artifact,
    registered_v1_metadata,
)


def test_registry_loader_checks_hash_and_json_format(tmp_path):
    artifact = tmp_path / "model.json"
    artifact.write_text(json.dumps({"format": "just4park-json-model-v1", "weights": [1]}))
    digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
    assert load_trusted_json_artifact(artifact, expected_sha256=digest, allowed_root=tmp_path)[
        "weights"
    ] == [1]
    with pytest.raises(ValueError, match="checksum"):
        load_trusted_json_artifact(artifact, expected_sha256="0" * 64, allowed_root=tmp_path)


def test_registry_loader_rejects_non_json_artifact(tmp_path):
    artifact = tmp_path / "model.pkl"
    artifact.write_bytes(b"not trusted")
    with pytest.raises(ValueError, match="JSON"):
        load_trusted_json_artifact(
            artifact,
            expected_sha256=hashlib.sha256(artifact.read_bytes()).hexdigest(),
            allowed_root=tmp_path,
        )


def test_registry_metadata_freezes_artifact_identity_and_weight_configuration():
    from services.prediction_service.v1 import Observation, model_artifact

    observation = Observation(
        lot_id="tlv_10",
        observed_at=datetime(2026, 12, 1, 10, tzinfo=UTC),
        fetched_at=datetime(2026, 12, 1, 10, 1, tzinfo=UTC),
        status="AVAILABLE",
        available=True,
    )
    artifact = model_artifact([observation], "a" * 64)
    metadata = registered_v1_metadata(
        artifact,
        artifact_path="parking-v1.json",
        artifact_sha256="b" * 64,
        registered_at=datetime(2026, 12, 2, tzinfo=UTC),
    )
    assert metadata.model_id == "parking-availability-v1"
    assert metadata.model_version == "1.1.0"
    assert metadata.artifact_sha256 == "b" * 64
    assert metadata.dataset_sha256 == "a" * 64
    assert metadata.trained_at == datetime(2026, 12, 2, tzinfo=UTC)
    assert metadata.supported_lots == ["tlv_10"]
    assert metadata.calibration_metadata["status"] == "not_calibrated"
    assert metadata.calibration_metadata["weight_configuration"] == artifact["config"]
    with pytest.raises(ValueError, match="configuration checksum"):
        registered_v1_metadata(
            dict(artifact, config={"current_max_age_seconds": 1}),
            artifact_path="parking-v1.json",
            artifact_sha256="b" * 64,
        )


def test_outcome_matching_uses_nearest_eligible_status_without_collapsing_limited():
    target = datetime(2026, 12, 10, tzinfo=UTC)
    rows = [
        {
            "observed_at": target + timedelta(seconds=60),
            "fetched_at": target + timedelta(seconds=65),
            "status": "LIMITED",
            "source": "live",
        },
        {
            "observed_at": target + timedelta(seconds=20),
            "fetched_at": target + timedelta(seconds=25),
            "status": "AVAILABLE",
            "source": "live",
        },
        {
            "observed_at": target,
            "fetched_at": target,
            "status": "FULL",
            "source": "sample",
        },
    ]
    result = match_outcome(target, rows)
    assert result is not None
    assert result["actual_status"] == "AVAILABLE"
    assert result["actual_binary_outcome"] is True
    assert result["matching_offset_seconds"] == 20


def test_outcome_matching_preserves_limited_as_nonbinary_and_missing_as_unresolved():
    target = datetime(2026, 12, 10, tzinfo=UTC)
    limited = {
        "observed_at": target,
        "fetched_at": target,
        "status": "LIMITED",
        "source": "live",
    }
    assert match_outcome(target, [limited])["actual_binary_outcome"] is None
    assert match_outcome(target, []) is None


def test_outcome_matching_rejects_pre_target_fetch_and_preserves_collection_identity():
    target = datetime(2026, 12, 10, tzinfo=UTC)
    before_target = {
        "observed_at": target - timedelta(seconds=10),
        "fetched_at": target - timedelta(seconds=2),
        "status": "AVAILABLE",
        "source": "live",
    }
    after_target = {
        "observed_at": target + timedelta(seconds=20),
        "fetched_at": target + timedelta(seconds=25),
        "status": "FULL",
        "source": "cv",
        "collection_cycle_id": "cycle-42",
    }
    result = match_outcome(target, [before_target, after_target])
    assert result is not None
    assert result["actual_status"] == "FULL"
    assert result["actual_binary_outcome"] is False
    assert result["collection_cycle_id"] == "cycle-42"


def test_outcome_metrics_separate_forecast_coverage_from_matured_binary_scores():
    target = datetime(2026, 12, 10, 9, tzinfo=UTC)
    rows = [
        {
            "model_horizon_minutes": 30,
            "model_version": "1.0.0",
            "source": "manifest_declared_real_gis_training_candidates",
            "probability_available": 0.8,
            "outcome_available": True,
            "actual_status": "AVAILABLE",
            "actual_observed_at": target,
            "lot_id": "tlv_10",
            "current_occupancy": "AVAILABLE",
            "target_local_hour": 11,
            "target_day_type": "weekday",
            "fallback_level": 3,
            "persistence_probability": 1.0,
            "historical_probability": 0.6,
        },
        {
            "model_horizon_minutes": 30,
            "model_version": "1.0.0",
            "source": "manifest_declared_real_gis_training_candidates",
            "probability_available": 0.4,
            "outcome_available": None,
            "actual_status": "LIMITED",
            "actual_observed_at": target,
            "lot_id": "tlv_10",
            "current_occupancy": "FULL",
            "target_local_hour": 11,
            "target_day_type": "weekday",
            "fallback_level": 4,
            "persistence_probability": 0.0,
            "historical_probability": 0.5,
        },
        {
            "model_horizon_minutes": 30,
            "model_version": "1.0.0",
            "source": "manifest_declared_real_gis_training_candidates",
            "probability_available": None,
            "outcome_available": None,
            "actual_observed_at": None,
            "lot_id": "tlv_11",
            "current_occupancy": "FULL",
            "target_local_hour": 11,
            "target_day_type": "weekday",
            "fallback_level": 5,
        },
    ]
    metrics = next(
        row for row in evaluate_horizon_rows(rows) if row["model_horizon_minutes"] == 30
    )
    assert metrics["sample_count"] == 1
    assert metrics["forecast_coverage"] == pytest.approx(2 / 3)
    assert metrics["outcome_matching_coverage"] == 1.0
    assert metrics["brier_skill_vs_persistence"] is None
    assert metrics["brier_skill_vs_historical"] == pytest.approx(0.75)
    breakdown = next(
        row
        for row in evaluate_breakdowns(rows, dimensions=("current_occupancy",))
        if row["value"] == "AVAILABLE" and row["model_horizon_minutes"] == 30
    )
    assert breakdown["sample_count"] == 1
    assert breakdown["brier_score"] == pytest.approx(0.04)
