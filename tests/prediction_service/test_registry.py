import hashlib
import json
from datetime import UTC, datetime, timedelta

import pytest

from services.prediction_service.evaluation import match_outcome
from services.prediction_service.registry import load_trusted_json_artifact


def test_registry_loader_checks_hash_and_json_format(tmp_path):
    artifact = tmp_path / "model.json"
    artifact.write_text(json.dumps({"format": "just4park-json-model-v1", "weights": [1]}))
    digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
    assert load_trusted_json_artifact(
        artifact, expected_sha256=digest, allowed_root=tmp_path
    )["weights"] == [1]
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
