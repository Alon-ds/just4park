from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from services.prediction_service.temporal import observation_known_as_of


def test_observation_is_known_only_after_fetch_and_before_cutoff() -> None:
    observed = datetime(2026, 12, 1, 10, tzinfo=UTC)
    fetched = observed + timedelta(minutes=1)
    cutoff = fetched

    assert observation_known_as_of(observed, fetched, cutoff)
    assert not observation_known_as_of(observed, fetched + timedelta(seconds=1), cutoff)
    assert not observation_known_as_of(observed, fetched, fetched - timedelta(seconds=1))


@pytest.mark.parametrize(
    ("observed", "fetched"),
    [
        (None, datetime(2026, 12, 1, 10, tzinfo=UTC)),
        (datetime(2026, 12, 1, 10), datetime(2026, 12, 1, 10, tzinfo=UTC)),
        (datetime(2026, 12, 1, 10, tzinfo=UTC), None),
        (datetime(2026, 12, 1, 10, tzinfo=UTC), datetime(2026, 12, 1, 10)),
    ],
)
def test_missing_or_naive_source_timestamps_are_not_known(observed, fetched) -> None:
    cutoff = datetime(2026, 12, 1, 11, tzinfo=UTC)
    assert not observation_known_as_of(observed, fetched, cutoff)


def test_naive_cutoff_is_rejected() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        observation_known_as_of(
            datetime(2026, 12, 1, 10, tzinfo=UTC),
            datetime(2026, 12, 1, 10, tzinfo=UTC),
            datetime(2026, 12, 1, 11),
        )


def test_equivalent_timezone_instants_compare_as_utc() -> None:
    jerusalem = ZoneInfo("Asia/Jerusalem")
    observed = datetime(2026, 10, 25, 1, 30, tzinfo=jerusalem, fold=1)
    fetched_utc = observed.astimezone(UTC) + timedelta(minutes=1)
    fetched = fetched_utc.astimezone(jerusalem)
    cutoff_utc = fetched.astimezone(UTC)

    assert observed.fold == 1
    assert fetched.fold == 1
    assert observation_known_as_of(observed, fetched, cutoff_utc)
