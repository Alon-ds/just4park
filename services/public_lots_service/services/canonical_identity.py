"""Reviewed logical identity mappings for duplicate public parking records.

Mappings are based on the read-only Search V3.1 identity audit. They affect
search processing only; historical database records and foreign keys remain
unchanged. Pairs requiring manual review are intentionally absent.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from services.shared.config import settings

# alias lot ID -> active canonical lot ID. See
# reports/audits/search_v3_1_canonical_identity_audit_2026-12-10.csv.
PROPOSED_CANONICAL_LOT_ALIASES: dict[str, str] = {
    "tlv_249": "tlv_2000",
    "tlv_245": "tlv_2003",
    "tlv_244": "tlv_2004",
    "tlv_243": "tlv_2005",
    "tlv_242": "tlv_2006",
    "tlv_241": "tlv_2007",
    "tlv_240": "tlv_2008",
    "tlv_234": "tlv_2010",
    "tlv_231": "tlv_2012",
    "tlv_330": "tlv_2013",
    "tlv_229": "tlv_2014",
    "tlv_225": "tlv_2016",
    "tlv_224": "tlv_2017",
    "tlv_223": "tlv_2018",
    "tlv_302": "tlv_202",
    "tlv_222": "tlv_2020",
    "tlv_320": "tlv_2021",
    "tlv_219": "tlv_2022",
    "tlv_217": "tlv_2024",
    "tlv_215": "tlv_2025",
    "tlv_212": "tlv_2026",
    "tlv_307": "tlv_2029",
    "tlv_256": "tlv_2034",
    "tlv_257": "tlv_2035",
    "tlv_210": "tlv_57",
}

APPROVED_CANONICAL_LOT_ALIASES: dict[str, str] = {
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

PENDING_CANONICAL_LOT_ALIASES: dict[str, str] = {
    alias: canonical
    for alias, canonical in PROPOSED_CANONICAL_LOT_ALIASES.items()
    if alias not in APPROVED_CANONICAL_LOT_ALIASES
}

# Pairs rejected from automatic collapsing and retained for manual review.
# Each tuple is (GIS-active source ID, other source ID), per the V3.1 audit.
MANUAL_REVIEW_CANONICAL_PAIRS: tuple[tuple[str, str], ...] = (
    ("tlv_2002", "tlv_246"),
    ("tlv_2011", "tlv_233"),
    ("tlv_2033", "tlv_301"),
    ("tlv_2028", "tlv_211"),
    ("tlv_2036", "tlv_73"),
    ("tlv_80", "tlv_206"),
)


def canonical_aliases_enabled() -> bool:
    """Return True only if the setting SEARCH_V2_CANONICAL_ALIASES_ENABLED is on.

    By default the alias lots stay separate; merging them needs explicit approval.
    """
    return settings.SEARCH_V2_CANONICAL_ALIASES_ENABLED


CANONICAL_LOT_ALIASES: dict[str, str] = APPROVED_CANONICAL_LOT_ALIASES


def canonical_lot_id(lot_id: str, aliases: dict[str, str] | None = None) -> str:
    """Return the "main" lot id for a lot id that may be an alias of another lot.

    Example: if A is an alias of B and B is an alias of C, then A gives C. If the alias map has a
    loop (A -> B -> A) it raises ValueError instead of running forever. If aliases are not enabled,
    the id is returned unchanged.
    """
    mapping = (
        (APPROVED_CANONICAL_LOT_ALIASES if canonical_aliases_enabled() else {})
        if aliases is None
        else aliases
    )
    current = lot_id
    seen = {current}
    while current in mapping:
        current = mapping[current]
        if current in seen:
            raise ValueError("canonical parking identity mapping contains a cycle")
        seen.add(current)
    return current


def collapse_candidate_rows[LotRow](
    rows: Sequence[tuple[LotRow, float]],
    *,
    lot_id: Callable[[LotRow], str],
    duplicate_key: Callable[[LotRow], str] | None = None,
    aliases: dict[str, str] | None = None,
) -> list[tuple[str, LotRow, float]]:
    """Make sure each real parking lot appears only once in the search results, even if the data has
    several records for it.

    If the main record is inside the search radius, it is used. If only an alias record is inside
    the radius, its position is kept but the main lot id is used from then on, so occupancy,
    prediction, price and ranking all refer to the same lot.
    """
    grouped: dict[str, list[tuple[LotRow, float]]] = {}
    seen_duplicate_keys: set[str] = set()
    for row, distance_m in rows:
        if duplicate_key is not None:
            key = duplicate_key(row)
            if key and key in seen_duplicate_keys:
                continue
            if key:
                seen_duplicate_keys.add(key)
        resolved = canonical_lot_id(lot_id(row), aliases)
        grouped.setdefault(resolved, []).append((row, distance_m))

    collapsed: list[tuple[str, LotRow, float]] = []
    for canonical_id, candidates in grouped.items():
        representative = next(
            (item for item in candidates if lot_id(item[0]) == canonical_id),
            min(candidates, key=lambda item: item[1]),
        )
        collapsed.append((canonical_id, representative[0], representative[1]))
    return collapsed
