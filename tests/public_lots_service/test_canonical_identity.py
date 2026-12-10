from dataclasses import dataclass

import pytest

from services.public_lots_service.services.canonical_identity import (
    CANONICAL_LOT_ALIASES,
    canonical_lot_id,
    collapse_candidate_rows,
)


@dataclass
class Lot:
    id: str


def test_search_candidates_collapse_to_one_canonical_identity() -> None:
    canonical = Lot("tlv_2000")
    alias = Lot("tlv_249")
    rows = collapse_candidate_rows(
        [(alias, 20.0), (canonical, 25.0)], lot_id=lambda row: row.id
    )
    assert rows == [("tlv_2000", canonical, 25.0)]


def test_alias_keeps_nearest_spatial_row_when_canonical_is_outside_radius() -> None:
    alias = Lot("tlv_249")
    rows = collapse_candidate_rows([(alias, 20.0)], lot_id=lambda row: row.id)
    assert rows == [("tlv_2000", alias, 20.0)]


def test_identity_map_contains_only_audited_high_confidence_pairs() -> None:
    assert len(CANONICAL_LOT_ALIASES) == 25
    assert canonical_lot_id("tlv_249") == "tlv_2000"
    assert canonical_lot_id("tlv_246") == "tlv_246"  # manual review


def test_cyclic_identity_mapping_fails_closed() -> None:
    with pytest.raises(ValueError, match="cycle"):
        canonical_lot_id("a", {"a": "b", "b": "a"})
