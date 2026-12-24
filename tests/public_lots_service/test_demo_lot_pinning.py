from services.public_lots_service.services.demo_lot import DEMO_LOT, keep_demo_visible


def ids(items: list[str]) -> list[str]:
    return keep_demo_visible(items, 3, lambda i: i)


def test_demo_lot_ranked_below_the_cut_replaces_the_last_slot() -> None:
    assert ids(["a", "b", "c", "d", DEMO_LOT.id]) == ["a", "b", DEMO_LOT.id]


def test_demo_lot_already_in_the_top_keeps_the_ranking() -> None:
    assert ids(["a", DEMO_LOT.id, "c", "d"]) == ["a", DEMO_LOT.id, "c"]


def test_without_a_demo_lot_the_top_is_unchanged() -> None:
    assert ids(["a", "b", "c", "d"]) == ["a", "b", "c"]


def test_short_lists_are_returned_whole() -> None:
    assert ids([DEMO_LOT.id]) == [DEMO_LOT.id]
    assert ids([]) == []
