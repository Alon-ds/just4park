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


@pytest.mark.parametrize("column", ["observed_at", "fetched_at"])
def test_naive_real_timestamp_is_quarantined_before_utc_conversion(column: str) -> None:
    raw = frame([0, 15])
    raw[column] = raw[column].dt.tz_localize(None)
    assert t.normalize(raw).empty


def test_missing_real_fetch_timestamp_is_quarantined() -> None:
    assert t.normalize(frame([0, 15]).drop(columns="fetched_at")).empty


def test_missing_fetch_compatibility_is_explicitly_synthetic_only() -> None:
    raw = frame([0, 15], source_type=["synthetic", "real_gis"]).drop(columns="fetched_at")
    assert t.normalize(raw).empty
    compatible = t.normalize(raw, synthetic_compat=True)
    assert compatible["source_type"].tolist() == ["synthetic"]


def test_empty_normalized_input_has_structured_error() -> None:
    report = t.run_experiment(frame([0]).iloc[:0])
    assert report["error"] == "no labelled examples"
    assert report["synthetic_only"] is True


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
    report = t.run_experiment(frame([0, 15]).drop(columns="fetched_at"), horizon_minutes=15)
    assert report["synthetic_only"] is True


def test_target_fetch_timestamp_is_preserved() -> None:
    raw = frame([0, 15], status=["AVAILABLE", "FULL"])
    raw.loc[1, "fetched_at"] = START + pd.to_timedelta(5, unit="h")
    row = t.build_examples(t.normalize(raw), 15).iloc[0]
    assert row["target_fetched_at"] == raw.loc[1, "fetched_at"]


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


@pytest.mark.parametrize("reverse", [False, True])
def test_late_provider_correction_does_not_change_earlier_cutoff(reverse: bool) -> None:
    observed = START
    rows = pd.DataFrame(
        {
            "lot_id": ["lot-a", "lot-a"],
            "observed_at": [observed, observed],
            "fetched_at": [
                observed + pd.Timedelta(10, unit="s"),
                observed + pd.Timedelta(1, unit="h"),
            ],
            "status": ["AVAILABLE", "FULL"],
            "source_type": ["real_gis", "real_gis"],
            "source_record_id": ["provider-1", "provider-1"],
        }
    )
    if reverse:
        rows = rows.iloc[::-1]

    normalized = t.normalize(rows)

    assert normalized["status"].tolist() == ["AVAILABLE", "FULL"]
    assert normalized["fetched_at"].is_monotonic_increasing
    before_correction = t.normalize(rows, as_of=observed + pd.Timedelta(30, unit="m"))
    after_correction = normalized[normalized["fetched_at"] <= observed + pd.Timedelta(2, unit="h")]
    assert before_correction["status"].tolist() == ["AVAILABLE"]
    assert after_correction["status"].tolist() == ["AVAILABLE", "FULL"]


def test_multiple_corrections_preserve_each_cutoff_version() -> None:
    observed = START
    rows = pd.DataFrame(
        {
            "lot_id": ["lot-a"] * 3,
            "observed_at": [observed] * 3,
            "fetched_at": [
                observed + pd.Timedelta(10, unit="s"),
                observed + pd.Timedelta(1, unit="h"),
                observed + pd.Timedelta(2, unit="h"),
            ],
            "status": ["AVAILABLE", "FULL", "LIMITED"],
            "source_type": ["real_gis"] * 3,
            "source_record_id": ["provider-1"] * 3,
        }
    ).iloc[::-1]

    before_first_correction = t.normalize(rows, as_of=observed + pd.Timedelta(30, unit="m"))
    between_corrections = t.normalize(rows, as_of=observed + pd.Timedelta(90, unit="m"))
    after_second_correction = t.normalize(rows, as_of=observed + pd.Timedelta(3, unit="h"))

    assert before_first_correction["status"].tolist() == ["AVAILABLE"]
    assert between_corrections["status"].tolist() == ["AVAILABLE", "FULL"]
    assert after_second_correction["status"].tolist() == ["AVAILABLE", "FULL", "LIMITED"]


def test_tournament_cutoff_requires_timezone_aware_timestamp() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        t.normalize(frame([0]), as_of=pd.Timestamp("2026-01-01T00:00:00"))


def test_experiment_uses_explicit_historical_cutoff() -> None:
    observed = START
    rows = pd.DataFrame(
        {
            "lot_id": ["lot-a", "lot-a"],
            "observed_at": [observed, observed],
            "fetched_at": [
                observed + pd.Timedelta(10, unit="s"),
                observed + pd.Timedelta(1, unit="h"),
            ],
            "status": ["AVAILABLE", "FULL"],
            "source_type": ["real_gis", "real_gis"],
        }
    )
    cutoff = observed + pd.Timedelta(30, unit="m")

    report = t.run_experiment(rows, as_of=cutoff)

    assert report["dataset_sha256"] == t.dataset_sha256(t.normalize(rows, as_of=cutoff))


def test_real_data_experiment_requires_explicit_cutoff() -> None:
    report = t.run_experiment(frame([0, 15]), horizon_minutes=15)

    assert report["error"] == "real-data experiments require an explicit as_of cutoff"


def test_conflicting_provider_versions_at_same_fetch_are_flagged() -> None:
    rows = frame([0, 0], status=["AVAILABLE", "FULL"])

    normalized = t.normalize(rows)

    assert len(normalized) == 2
    assert normalized["conflict"].tolist() == [True, True]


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
