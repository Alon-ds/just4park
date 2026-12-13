"""Old municipal observations remain visible as age, never as current availability."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from services.public_lots_service.services import s3_occupancy_reader
from services.public_lots_service.services.occupancy_provider import (
    _snapshot_reading,
    get_occupancies,
)
from services.shared.config import settings
from services.shared.models import LotStatus


def test_local_snapshot_older_than_freshness_limit_has_unknown_current_status() -> None:
    now = datetime(2026, 12, 10, 15, 0, tzinfo=UTC)
    observed = now - timedelta(minutes=11)
    snapshot = SimpleNamespace(
        status=LotStatus.AVAILABLE,
        confidence=1.0,
        source="live",
        observed_at=observed,
        fetched_at=observed,
        free_spots=9,
    )

    reading = _snapshot_reading(snapshot, now)

    assert reading is not None
    assert (reading.status, reading.source, reading.is_stale) == (
        LotStatus.UNKNOWN,
        "none",
        True,
    )
    assert reading.confidence == 0.0
    assert reading.free_spots is None
    assert reading.freshness_minutes == 11
    assert reading.observed_at == observed


@pytest.mark.asyncio
async def test_stale_s3_cycle_cannot_supply_current_occupancy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime(2026, 12, 10, 15, 0, tzinfo=UTC)
    observed = now - timedelta(minutes=11)

    async def latest(_lot_ids: list[str], now: datetime):
        return {
            "tlv_1": s3_occupancy_reader.S3OccupancyState(
                status=LotStatus.FULL,
                observed_at=observed,
                fetched_at=observed,
            )
        }

    monkeypatch.setattr(settings, "GIS_S3_LATEST_ENABLED", True)
    monkeypatch.setattr(settings, "PUBLIC_LOT_FORECASTS_ENABLED", False)
    monkeypatch.setattr(s3_occupancy_reader, "get_latest_occupancies", latest)

    reading = (await get_occupancies(None, ["tlv_1"], now, now=now))["tlv_1"]

    assert (reading.status, reading.source, reading.is_stale) == (
        LotStatus.UNKNOWN,
        "none",
        True,
    )
    assert reading.confidence == 0.0
    assert reading.freshness_minutes == 11
