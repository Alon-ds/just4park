from scripts import gen_mobile_contract_fixtures as gen


def test_mobile_fixtures_match_the_current_backend_schemas() -> None:
    """Run `python -m scripts.gen_mobile_contract_fixtures` after changing the V2 or lot schemas."""
    for name, payload in gen.fixtures().items():
        committed = (gen.FIXTURE_DIR / name).read_text(encoding="utf-8")
        assert committed == gen.render(payload), f"{name} is stale"


def test_fixtures_cover_the_price_and_occupancy_shapes_the_adapter_must_handle() -> None:
    lots = gen.search_v2_response()["recommendations"]
    assert {lot["price"]["status"] for lot in lots} == {"exact", "estimated", "unavailable"}
    assert lots[0]["current_occupancy"]["status"] == "AVAILABLE"
    assert "tier" not in lots[0]["current_occupancy"]
