import pandas as pd

from scripts.analyze_prediction_transitions import summarize


def test_transition_summary_reports_conditionals_days_and_unavailable_ci(tmp_path) -> None:
    start = pd.Timestamp("2026-12-01T00:00:00Z")
    rows = []
    for i in range(12):
        fetched = start + pd.to_timedelta(i * 10 + 1, unit="min")
        rows.append(
            {
                "lot_id": "tlv_1",
                "observed_at": start.isoformat(),
                "fetched_at": fetched.isoformat(),
                "status": "AVAILABLE" if i % 3 else "FULL",
                "source_type": "real_gis",
            }
        )
    path = tmp_path / "observations.csv"
    pd.DataFrame(rows).to_csv(path, index=False)

    row = summarize(path, horizons=(10,))[0]

    assert row["common_cohort"] is True
    assert row["examples"] > 0
    assert row["local_issue_days"] == 1
    assert 0 <= row["p_available_given_available_now"] <= 1
    assert 0 <= row["balanced_accuracy"] <= 1
    assert row["confidence_intervals"]["persistence_brier_95"] is None
    assert set(row["per_local_day"]) == {"2026-12-01"}
