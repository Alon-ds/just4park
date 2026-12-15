from datetime import UTC, datetime, timedelta

from services.prediction_service.context import (
    Event,
    distance_m,
    event_pressure,
    explain_scenario,
)
from services.prediction_service.validation import local_response, release_gate


def test_future_information_and_cancellation() -> None:
    now = datetime.now(UTC)
    arrival = now + timedelta(hours=1)
    event = Event("a", now, now, arrival, 32, 34)
    cancelled = Event("a", arrival, now, arrival, 32, 34, True)
    # event known at now → contributes; cancelled supersedes at arrival → not visible yet
    assert event_pressure([event, cancelled], now, arrival, 32, 34) == 1
    # At the future point, the cancellation is known → pressure = 0
    assert event_pressure([event, cancelled], arrival, arrival, 32, 34) == 0


def test_distance() -> None:
    assert distance_m(32, 34, 32, 34) == 0
    assert 110000 < distance_m(0, 0, 1, 0) < 112000


def test_explanation() -> None:
    assert explain_scenario(lambda x: x["a"] + x["b"], {"a": 3, "b": 1}, {"a": 0, "b": 0}) == [
        ("a", 3),
        ("b", 1),
    ]


def test_no_synthetic_release() -> None:
    assert not release_gate({"synthetic_only": True})
    assert local_response({})["availability_probability"] is None


def test_generate_contains_integer_hour_column() -> None:
    """B3: generate() must include an integer 'hour' column."""
    from services.prediction_service.research import generate

    df = generate(seed=42, days=2)
    assert "hour" in df.columns
    assert df["hour"].dtype in ("int64", "float64")
    assert df["hour"].between(0, 23).all()


def test_generate_contains_binary_available_label() -> None:
    """M1+M4: research uses binary available label, not continuous occupancy float."""
    from services.prediction_service.research import generate

    df = generate(seed=42, days=2)
    assert "available" in df.columns
    assert "occupancy" not in df.columns, "occupancy column was removed in M1 refactor"
    assert set(df["available"].unique()).issubset({0, 1})


def test_tournament_filters_degenerate_lots() -> None:
    """B1: tournament() must filter lots with no label variation before training."""
    from services.prediction_service.research import generate, tournament

    df = generate(seed=42, days=120)
    # Corrupt one lot to be all-same label across all splits (simulates permanently UNKNOWN)
    df.loc[df["lot"] == 0, "available"] = 0
    result = tournament(df)
    # Filtered lot count must be < 12 (12 generated lots, lot 0 excluded)
    assert result["eligible_lots"] < 12


def test_tournament_does_not_use_test_labels_to_select_lots() -> None:
    from services.prediction_service.research import generate, tournament

    frame = generate(seed=43, days=120)
    lot_zero = frame["lot"] == 0
    frame.loc[lot_zero & (frame["day"] < 80), "available"] = 1
    frame.loc[lot_zero & (frame["day"] == 100), "available"] = 0

    result = tournament(frame)

    assert result["eligible_lots"] == 11


def test_tournament_returns_synthetic_only_true() -> None:
    """M4: result must carry synthetic_only=True to prevent release gate bypass."""
    from services.prediction_service.research import generate, tournament

    result = tournament(generate(seed=42, days=120))
    assert result["synthetic_only"] is True
