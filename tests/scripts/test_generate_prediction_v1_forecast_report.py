from datetime import UTC, datetime

from scripts.generate_prediction_v1_forecast_report import DEFAULT_HORIZONS, forecast_rows
from services.prediction_service.v1 import HistoricalParkingModel, Observation


def test_forecast_report_preserves_candidate_eta_zero_and_unavailable_separately():
    dates = [datetime(2026, 11, day, 8, tzinfo=UTC) for day in (4, 11, 18, 25)] + [
        datetime(2026, 12, 2, 8, tzinfo=UTC)
    ]
    model = HistoricalParkingModel(
        tuple(Observation("lot", at, at, "AVAILABLE", True) for at in dates),
        "a" * 64,
        "1.0.0",
    )
    issue = datetime(2026, 12, 9, 8, tzinfo=UTC)
    lot = {
        "lot_id": "lot",
        "name": "Real lot",
        "latitude": 32.0,
        "longitude": 34.0,
        "issue_at": issue,
        "current_status": "FULL",
        "current_source": "live",
        "current_observed_at": issue,
        "current_fetched_at": issue,
    }

    rows = forecast_rows(model, [lot])

    assert len(rows) == 13
    seven = next(row for row in rows if row["exact_horizon_minutes"] == 7)
    assert seven["rounded_horizon_minutes"] == 10
    assert seven["actual_arrival_at"] == "2026-12-09T08:07:00+00:00"
    # A constant-outcome history abstains by design; the report must say so explicitly.
    assert (seven["experimental_probability"] is None) == (
        seven["reliability"] == "insufficient evidence; abstained"
    )
    assert seven["production_probability"] is None
    max_horizon = next(row for row in rows if row["exact_horizon_minutes"] == 2880)
    assert max_horizon["experimental_probability"] is None
    assert "weekend" in max_horizon["unavailable_reason"]
    assert DEFAULT_HORIZONS == (7, 14, 23, 27, 45, 60, 90, 120, 180, 360, 720, 1440, 2880)
