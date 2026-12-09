import hashlib
import json
from datetime import UTC, datetime, timedelta

import pytest

from services.prediction_service.evaluation import match_outcome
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
    assert metadata.model_version == "1.0.0"
    assert metadata.artifact_sha256 == "b" * 64
    assert metadata.dataset_sha256 == "a" * 64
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
