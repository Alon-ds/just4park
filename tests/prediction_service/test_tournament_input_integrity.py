"""Regression checks for research input integrity and label availability."""

import numpy as np
import pandas as pd
import pytest

from services.prediction_service import tournament as t

START = pd.Timestamp("2026-01-01T00:00:00Z")


def frame(minutes: list[int], **extra: object) -> pd.DataFrame:
    times = pd.Series([START + pd.to_timedelta(m, unit="min") for m in minutes])
    return pd.DataFrame(
        {
            "lot_id": "lot-a",
            "observed_at": times,
            "fetched_at": times + pd.to_timedelta(20, unit="s"),
            "status": "AVAILABLE",
            "source_type": "real_gis",
            **extra,
        }
    )


@pytest.mark.parametrize("value", [np.nan, -1, 2, None])
def test_nonbinary_availability_is_unknown(value: object) -> None:
    raw = frame([0, 15], available=[1, value]).drop(columns="status")
    assert t.normalize(raw)["status"].tolist() == ["AVAILABLE", "UNKNOWN"]


def test_observation_cannot_precede_its_actual_measurement() -> None:
    raw = frame([0, 15])
    raw.loc[0, "fetched_at"] = START - pd.to_timedelta(1, unit="s")
    assert t.normalize(raw)["observed_at"].tolist() == [START + pd.to_timedelta(15, unit="min")]


@pytest.mark.parametrize("lot_id", [None, "", "  "])
def test_missing_lot_identity_is_not_a_lot(lot_id: object) -> None:
    raw = frame([0, 15], lot_id=[lot_id, "lot-a"])
    assert t.normalize(raw)["lot_id"].tolist() == ["lot-a"]


def test_malformed_timestamp_does_not_crash_normalization() -> None:
    raw = frame([0, 15]).astype({"observed_at": str})
    raw.loc[0, "observed_at"] = "bad timestamp"
    assert len(t.normalize(raw)) == 1


def test_empty_normalized_input_has_structured_error() -> None:
    report = t.run_experiment(frame([0]).iloc[:0])
    assert report["error"] == "no labelled examples"
    assert report["synthetic_only"] is True


def test_lot_without_a_fresh_binary_issue_state_returns_no_examples() -> None:
    raw = frame([0], status=["UNKNOWN"])
    examples = t.build_examples(t.normalize(raw), horizon_minutes=15, issue_stride_minutes=10)
    assert examples.empty


def test_fresh_refetch_separates_poll_freshness_from_status_duration() -> None:
    raw = pd.DataFrame(
        {
            "lot_id": ["lot-a", "lot-a", "lot-a"],
            "observed_at": [START, START, START + pd.to_timedelta(21, unit="min")],
            "fetched_at": [
                START + pd.to_timedelta(20, unit="s"),
                START + pd.to_timedelta(10 * 60 + 20, unit="s"),
                START + pd.to_timedelta(21 * 60 + 20, unit="s"),
            ],
            "status": ["AVAILABLE", "AVAILABLE", "FULL"],
            "source_type": "real_gis",
        }
    )
    examples = t.build_examples(t.normalize(raw), horizon_minutes=10, issue_stride_minutes=10)

    row = examples.loc[examples["as_of"] == START + pd.to_timedelta(11 * 60 + 20, unit="s")]
    assert len(row) == 1
    assert row.iloc[0]["cur_available"] == 1
    assert row.iloc[0]["age_seconds"] == pytest.approx(60)
    assert row.iloc[0]["status_duration_seconds"] == pytest.approx(680)


def test_repeated_poll_samples_can_label_state_without_provider_status_change() -> None:
    raw = pd.DataFrame(
        {
            "lot_id": ["lot-a", "lot-a", "lot-a"],
            "observed_at": [START, START, START],
            "fetched_at": [
                START + pd.to_timedelta(20, unit="s"),
                START + pd.to_timedelta(10 * 60 + 20, unit="s"),
                START + pd.to_timedelta(11 * 60 + 20, unit="s"),
            ],
            "status": ["AVAILABLE", "AVAILABLE", "FULL"],
            "source_type": "real_gis",
        }
    )
    examples = t.build_examples(t.normalize(raw), horizon_minutes=10, issue_stride_minutes=10)
    assert len(examples) == 1
    assert examples.iloc[0]["target"] == 0
    assert examples.iloc[0]["target_sampled_at"] == START + pd.to_timedelta(11 * 60 + 20, unit="s")


@pytest.mark.parametrize("reverse", [False, True])
def test_synthetic_duplicate_cannot_become_real(reverse: bool) -> None:
    raw = frame([0, 15, 15], source_type=["real_gis", "real_gis", "synthetic"])
    raw.loc[2, "fetched_at"] += pd.to_timedelta(1, unit="s")
    if reverse:
        raw = raw.iloc[::-1]
    report = t.run_experiment(raw, horizon_minutes=15)
    assert report["synthetic_only"] is True
    assert report["provenance"] == "synthetic"


def test_missing_fetch_metadata_cannot_be_real() -> None:
    raw = frame([0, 15]).drop(columns="fetched_at")
    report = t.run_experiment(raw, horizon_minutes=15)
    assert report["synthetic_only"] is True
    assert t.normalize(raw).empty


def test_target_fetched_after_arrival_is_excluded() -> None:
    raw = frame([0, 15], status=["AVAILABLE", "FULL"])
    raw.loc[1, "fetched_at"] = START + pd.to_timedelta(5, unit="h")
    assert t.build_examples(t.normalize(raw), 15).empty


def test_target_correction_fetched_after_arrival_is_not_used() -> None:
    raw = frame([0, 15], status=["AVAILABLE", "FULL"])
    raw.loc[1, "fetched_at"] = START + pd.to_timedelta(18, unit="min")
    examples = t.build_examples(t.normalize(raw), 15)
    assert examples.empty


def test_late_unknown_correction_does_not_resurrect_older_binary_label() -> None:
    raw = frame([0, 15, 15], status=["AVAILABLE", "FULL", "UNKNOWN"])
    raw.loc[2, "fetched_at"] = START + pd.to_timedelta(18, unit="min")
    examples = t.build_examples(t.normalize(raw), 15)
    # At the arrival cutoff the FULL version is still authoritative. Once
    # the UNKNOWN correction is eligible, it must not fall back to FULL.
    assert examples["target"].tolist() == [0]
    assert examples["target_fetched_at"].tolist() == [raw.loc[1, "fetched_at"]]


def test_conflicting_corrections_received_at_same_time_are_quarantined() -> None:
    raw = frame([0, 15, 15], status=["AVAILABLE", "FULL", "UNKNOWN"])
    raw.loc[2, "fetched_at"] = raw.loc[1, "fetched_at"]
    normalized = t.normalize(raw)
    assert normalized["observed_at"].tolist() == [START]


def test_training_label_received_after_split_boundary_is_purged() -> None:
    times = pd.date_range(START, periods=13, freq="2h")
    examples = pd.DataFrame(
        {
            "as_of": times,
            "target_observed_at": times + pd.to_timedelta(15, unit="min"),
            "target_fetched_at": times + pd.to_timedelta(16, unit="min"),
        }
    )
    examples.loc[0, "target_fetched_at"] = START + pd.to_timedelta(13, unit="h")
    parts = t.split_by_time(examples)
    assert START not in set(parts["train"]["as_of"])
    assert START + pd.to_timedelta(2, unit="h") in set(parts["train"]["as_of"])


def test_normal_valid_input_is_preserved() -> None:
    raw = frame([0, 15], status=["AVAILABLE", "FULL"])
    obs = t.normalize(raw)
    assert t.provenance(obs) == "real"
    assert obs["status"].tolist() == ["AVAILABLE", "FULL"]
    examples = t.build_examples(obs, 15)
    assert examples["target"].tolist() == [0]
    assert examples["cur_available"].tolist() == [1]


def test_filtered_unknown_source_cannot_certify_real_dataset() -> None:
    raw = frame([0, 15, 30], source_type=["real_gis", "real_gis", "unknown"])
    raw.loc[2, "fetched_at"] = pd.NaT
    report = t.run_experiment(raw, horizon_minutes=15)
    assert report["provenance"] == "unknown"
    assert report["synthetic_only"] is True


def test_conflicting_synthetic_duplicate_cannot_certify_real_dataset() -> None:
    raw = frame(
        [0, 15, 15, 30],
        source_type=["real_gis", "real_gis", "synthetic", "real_gis"],
        status=["AVAILABLE", "AVAILABLE", "FULL", "FULL"],
    )
    report = t.run_experiment(raw, horizon_minutes=15)
    assert report["provenance"] == "synthetic"
    assert report["synthetic_only"] is True


def test_synthetic_tournament_still_runs_all_models() -> None:
    rows = []
    for i in range(4 * 24 * 4):
        for lot in range(2):
            observed = START + pd.to_timedelta(15 * i, unit="min")
            rows.append(
                {
                    "lot_id": f"synthetic-{lot}",
                    "observed_at": observed,
                    "fetched_at": observed + pd.to_timedelta(20, unit="s"),
                    "status": "FULL" if (i + lot) % 5 < 2 else "AVAILABLE",
                    "source_type": "synthetic",
                }
            )
    report = t.run_experiment(pd.DataFrame(rows), horizon_minutes=15)
    assert "error" not in report
    assert report["synthetic_only"] is True
    assert report["independent_review"] is False
    assert report["calibration_verified"] is False
    assert set(report["results"]) == set(t.CANDIDATES)
    assert all(0 <= item["brier_score"] <= 1 for item in report["results"].values())


def test_baseline_candidates_cover_global_lot_time_recency_and_smoothing() -> None:
    train = pd.DataFrame(
        {
            "lot_id": ["a", "a", "b", "b"],
            "target_weekday": [0, 0, 1, 1],
            "target_hour": [8, 8, 9, 9],
            "as_of": pd.date_range(START, periods=4, freq="D"),
            "target": [1, 1, 0, 0],
            "cur_available": [1, 0, 1, 0],
            "cur_limited": [0, 0, 0, 0],
            **{
                feature: [0.0] * 4
                for feature in t.FEATURES
                if feature not in {"cur_available", "cur_limited"}
            },
        }
    )
    models = t._fit_candidates(train)
    required = {
        "always_available",
        "global_empirical",
        "per_lot_empirical",
        "weekday_hour_empirical",
        "recency_weighted",
        "hierarchical_smoothed",
    }
    assert required <= set(models)
    probe = train.iloc[[0]].copy()
    probe.loc[:, "lot_id"] = "unseen"
    assert models["always_available"].predict(probe).tolist() == [1.0]
    assert models["global_empirical"].predict(probe).tolist() == [0.5]
    assert all(0 <= models[name].predict(probe)[0] <= 1 for name in required)
