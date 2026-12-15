from dataclasses import dataclass

import pytest

from services.public_lots_service.services.canonical_identity import (
    CANONICAL_LOT_ALIASES,
    PROPOSED_CANONICAL_LOT_ALIASES,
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
        [(alias, 20.0), (canonical, 25.0)],
        lot_id=lambda row: row.id,
        aliases=CANONICAL_LOT_ALIASES,
    )
    assert rows == [("tlv_2000", canonical, 25.0)]


def test_alias_keeps_nearest_spatial_row_when_canonical_is_outside_radius() -> None:
    alias = Lot("tlv_249")
    rows = collapse_candidate_rows(
        [(alias, 20.0)], lot_id=lambda row: row.id, aliases=CANONICAL_LOT_ALIASES
    )
    assert rows == [("tlv_2000", alias, 20.0)]


def test_same_source_identity_is_collapsed_but_distinct_lots_with_same_name_are_kept() -> None:
    first = type("Lot", (), {"id": "tlv_a", "source_id": "gis-1", "name": "Jaffa College"})()
    duplicate = type("Lot", (), {"id": "tlv_b", "source_id": "gis-1", "name": "Jaffa College"})()
    distinct = type("Lot", (), {"id": "tlv_c", "source_id": "gis-2", "name": "Jaffa College"})()
    rows = collapse_candidate_rows(
        [(first, 10.0), (duplicate, 12.0), (distinct, 14.0)],
        lot_id=lambda row: row.id,
        duplicate_key=lambda row: row.source_id,
        aliases={},
    )
    assert [row[0] for row in rows] == ["tlv_a", "tlv_c"]


def test_identity_map_contains_only_audited_high_confidence_pairs() -> None:
    assert len(CANONICAL_LOT_ALIASES) == 18
    assert canonical_lot_id("tlv_249") == "tlv_249"  # approval gate is closed by default
    assert canonical_lot_id("tlv_246") == "tlv_246"  # manual review


def test_approved_identity_map_is_explicit_and_reversible(monkeypatch) -> None:
    from services.public_lots_service.services import canonical_identity

    expected = {
        "tlv_249": "tlv_2000",
        "tlv_245": "tlv_2003",
        "tlv_242": "tlv_2006",
        "tlv_241": "tlv_2007",
        "tlv_240": "tlv_2008",
        "tlv_234": "tlv_2010",
        "tlv_231": "tlv_2012",
        "tlv_229": "tlv_2014",
        "tlv_225": "tlv_2016",
        "tlv_224": "tlv_2017",
        "tlv_222": "tlv_2020",
        "tlv_320": "tlv_2021",
        "tlv_219": "tlv_2022",
        "tlv_215": "tlv_2025",
        "tlv_212": "tlv_2026",
        "tlv_307": "tlv_2029",
        "tlv_256": "tlv_2034",
        "tlv_257": "tlv_2035",
    }
    assert canonical_identity.APPROVED_CANONICAL_LOT_ALIASES == expected
    monkeypatch.setattr(canonical_identity.settings, "SEARCH_V2_CANONICAL_ALIASES_ENABLED", True)
    assert canonical_identity.canonical_lot_id("tlv_249") == "tlv_2000"
    assert canonical_identity.canonical_lot_id("tlv_244") == "tlv_244"


def test_identity_pairs_are_partitioned_into_approved_pending_and_manual_review() -> None:
    from services.public_lots_service.services.canonical_identity import (
        MANUAL_REVIEW_CANONICAL_PAIRS,
        PENDING_CANONICAL_LOT_ALIASES,
    )

    assert len(CANONICAL_LOT_ALIASES) == 18
    assert len(PENDING_CANONICAL_LOT_ALIASES) == 7
    assert len(MANUAL_REVIEW_CANONICAL_PAIRS) == 6
    assert len(CANONICAL_LOT_ALIASES) + len(PENDING_CANONICAL_LOT_ALIASES) == len(
        PROPOSED_CANONICAL_LOT_ALIASES
    )


def test_cyclic_identity_mapping_fails_closed() -> None:
    with pytest.raises(ValueError, match="cycle"):
        canonical_lot_id("a", {"a": "b", "b": "a"})
