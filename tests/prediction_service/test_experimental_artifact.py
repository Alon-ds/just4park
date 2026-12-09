import pandas as pd

from scripts.generate_prediction_v3_experimental import _atomic_private, _current_features
from services.prediction_service import tournament as t


def test_current_features_exclude_context_fetched_after_issue() -> None:
    issue = pd.Timestamp("2026-12-09T07:38:00Z")
    history = pd.DataFrame(
        {
            "lot_id": ["tlv_1", "tlv_1"],
            "fetched_at": [
                issue - pd.to_timedelta(2, unit="min"),
                issue + pd.to_timedelta(1, unit="min"),
            ],
            "observed_at": [
                issue - pd.to_timedelta(30, unit="min"),
                issue + pd.to_timedelta(1, unit="min"),
            ],
            "status": ["AVAILABLE", "FULL"],
        }
    )
    current = pd.DataFrame(
        {
            "record_type": ["latest", "latest"],
            "lot_id": ["tlv_1", "tlv_1"],
            "status": ["AVAILABLE", "FULL"],
            "fetched_at": [
                issue - pd.to_timedelta(2, unit="min"),
                issue + pd.to_timedelta(1, unit="min"),
            ],
            "observed_at": [
                issue - pd.to_timedelta(30, unit="min"),
                issue + pd.to_timedelta(1, unit="min"),
            ],
        }
    )

    features = _current_features(history, current, issue, 10)

    assert len(features) == 1
    assert features.iloc[0]["cur_available"] == 1
    assert features.iloc[0]["recent_available_share"] == 1
    assert features.iloc[0]["age_seconds"] == 120
    assert features.columns.tolist() == ["lot_id", "target_hour", *t.FEATURES]


def test_private_artifact_write_is_owner_only_and_never_overwrites(tmp_path) -> None:
    artifact = tmp_path / "candidate.pkl"
    _atomic_private(artifact, b"research-only")
    assert artifact.read_bytes() == b"research-only"
    assert artifact.stat().st_mode & 0o777 == 0o600

    try:
        _atomic_private(artifact, b"replacement")
    except FileExistsError:
        pass
    else:
        raise AssertionError("artifact helper must refuse to overwrite an existing version")
    assert artifact.read_bytes() == b"research-only"
