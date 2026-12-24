"""The demo lot is shown beside the best real lots, never instead of one and never when full."""

from datetime import UTC, datetime

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from services.public_lots_service.services.demo_lot import (
    DEMO_LOT,
    Counts,
    seed_demo_lot,
    store_counts,
    top_with_demo,
)
from services.public_lots_service.services.ranking_v2 import CandidateV2
from services.shared.config import settings
from services.shared.models import LotStatus
from tests.public_lots_service.conftest import add_lot, add_snapshot


@pytest.fixture(autouse=True)
def demo_enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "DEMO_LOT_ENABLED", True)
    monkeypatch.setattr(settings, "GIS_S3_LATEST_ENABLED", False)


def candidate(lot_id: str, status: LotStatus = LotStatus.AVAILABLE) -> CandidateV2:
    return CandidateV2(lot_id, status, 1.0, False, "live", 1.0, 100.0)


def top(*items: str | CandidateV2) -> list[str]:
    ranked = [candidate(i) if isinstance(i, str) else i for i in items]
    return [c.lot_id for c in top_with_demo(ranked, 3, lambda c: c)]


def test_demo_lot_below_the_cut_is_added_and_no_real_lot_is_dropped() -> None:
    assert top("a", "b", "c", "d", DEMO_LOT.id) == ["a", "b", "c", DEMO_LOT.id]


def test_full_demo_lot_below_the_cut_is_not_added() -> None:
    assert top("a", "b", "c", candidate(DEMO_LOT.id, LotStatus.FULL)) == ["a", "b", "c"]


def test_demo_lot_already_in_the_top_keeps_the_ranking() -> None:
    assert top("a", DEMO_LOT.id, "c", "d") == ["a", DEMO_LOT.id, "c"]


def test_nothing_is_added_while_the_flag_is_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "DEMO_LOT_ENABLED", False)
    assert top("a", "b", "c", DEMO_LOT.id) == ["a", "b", "c"]


def test_without_a_demo_lot_the_top_is_unchanged() -> None:
    assert top("a", "b", "c", "d") == ["a", "b", "c"]
    assert top(DEMO_LOT.id) == [DEMO_LOT.id]
    assert top() == []


@pytest.mark.parametrize(
    ("enabled", "free", "is_shown"), [(True, 100, True), (True, 0, False), (False, 100, False)]
)
async def test_search_shows_three_real_lots_whatever_the_demo_lot_does(
    db_session: AsyncSession,
    authed_client: httpx.AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
    enabled: bool,
    free: int,
    is_shown: bool,
) -> None:
    # 100 of 500 is LIMITED, so the four available real lots rank above it.
    await seed_demo_lot(db_session)
    await store_counts(db_session, Counts(free, 500, datetime.now(UTC), "live"))
    for i in range(4):
        await add_lot(db_session, f"real-{i}", DEMO_LOT.lat, DEMO_LOT.lon)
        await add_snapshot(db_session, f"real-{i}", minutes_ago=1)
    await db_session.commit()
    monkeypatch.setattr(settings, "DEMO_LOT_ENABLED", enabled)
    r = await authed_client.post(
        "/v1/lots/search/v2",
        json={"destination": {"lat": DEMO_LOT.lat, "lon": DEMO_LOT.lon}, "routing_enabled": False},
    )
    ids = [lot["lot_id"] for lot in r.json()["recommendations"]]
    assert len(ids[:3]) == 3 and all(i.startswith("real-") for i in ids[:3])
    assert ids[3:] == ([DEMO_LOT.id] if is_shown else [])
