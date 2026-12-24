import json
from typing import Any

import pytest

from services.ai_service.agent.context import AgentContext
from services.ai_service.agent.tools import TEL_AVIV_PLACES, _lot_line, build_tools
from services.ai_service.rag.retriever import RagChunkOut, RetrievalResult
from services.shared.schemas.search_v2 import RecommendedLotSchema
from tests.ai_service.fakes import LISTING_ID, MockServices

START, END = "2030-01-02T10:00:00+02:00", "2030-01-02T12:00:00+02:00"


SEARCH: dict[str, Any] = {
    "destination_lat": 32.0753,
    "destination_lon": 34.7747,
    "radius_m": 800,
    "start_at": START,
    "end_at": END,
}


def search_input(**overrides: Any) -> dict[str, Any]:
    args = SEARCH.copy()
    args.update(overrides)
    return args


async def test_search_parking_marks_unknown_and_stale_explicitly(ctx: AgentContext) -> None:
    out = await build_tools(ctx)["search_parking"].ainvoke(SEARCH)
    unknown_line = next(line for line in out.splitlines() if "lot-unknown" in line)
    stale_line = next(line for line in out.splitlines() if "lot-stale" in line)
    near_line = next(line for line in out.splitlines() if "lot-near" in line)
    assert (
        "\u05d0\u05d9\u05df \u05e0\u05ea\u05d5\u05df \u05d6\u05de\u05d9\u05e0\u05d5\u05ea"
        in unknown_line
    )
    assert "\u05e4\u05e0\u05d5\u05d9" not in unknown_line
    assert "\u05e0\u05ea\u05d5\u05df \u05dc\u05d0 \u05e2\u05d3\u05db\u05e0\u05d9" in stale_line
    assert (
        "\u05d0\u05d9\u05df \u05e0\u05ea\u05d5\u05df" not in near_line
        and "\u05dc\u05d0 \u05e2\u05d3\u05db\u05e0\u05d9" not in near_line
    )
    assert "\u05e4\u05e0\u05d5\u05d9" in near_line


async def test_search_parking_includes_private_listings_with_ids(ctx: AgentContext) -> None:
    out = await build_tools(ctx)["search_parking"].ainvoke(SEARCH)
    assert LISTING_ID in out
    assert "\u05d7\u05e0\u05d9\u05d4 \u05e4\u05e8\u05d8\u05d9\u05ea" in out


async def test_search_parking_preserves_the_public_api_ranking(ctx: AgentContext) -> None:
    out = await build_tools(ctx)["search_parking"].ainvoke(SEARCH)
    lines = [line for line in out.splitlines() if line[:2].strip().rstrip(".").isdigit()]
    assert "lot-near" in lines[0]
    assert "lot-unknown" in lines[1]
    assert "lot-stale" in lines[2]
    assert LISTING_ID in lines[3]


async def test_search_parking_sends_a_strict_total_budget_for_the_full_stay(
    ctx: AgentContext, mock_services: MockServices
) -> None:
    out = await build_tools(ctx)["search_parking"].ainvoke(
        search_input(end_at="2030-01-02T16:00:00+02:00", max_price=25)
    )
    assert "lot-near" not in out  # 60 ILS verified total across the requested stay.
    assert "lot-unknown" not in out
    assert LISTING_ID not in out
    req = next(r for r in mock_services.requests if r.url.path == "/v1/lots/search/v2")
    assert json.loads(req.content)["max_total_agorot"] == 2500
    assert json.loads(req.content)["exit_at"] == "2030-01-02T16:00:00+02:00"
    listing_req = next(r for r in mock_services.requests if r.url.path == "/v1/listings/search")
    assert float(listing_req.url.params["max_price"]) == 25


async def test_search_parking_displays_only_the_verified_total_for_a_budget_match(
    ctx: AgentContext,
) -> None:
    out = await build_tools(ctx)["search_parking"].ainvoke(search_input(max_price=60))
    assert "lot-near" in out
    assert "lot-unknown" not in out
    assert "60.00" in out


async def test_search_parking_keeps_opted_in_unknown_prices_distinct_from_budget_matches(
    ctx: AgentContext,
) -> None:
    out = await build_tools(ctx)["search_parking"].ainvoke(
        search_input(max_price=25, include_unknown_price_alternatives=True)
    )
    section = "Parking alternatives with prices unavailable for budget verification:"
    assert "lot-unknown" in out.split(section)[1]
    assert "lot-unknown" not in out.split(section)[0]
    assert "lot-near" not in out


async def test_search_parking_partial_failure_still_reports_the_rest(
    ctx: AgentContext, mock_services: MockServices
) -> None:
    mock_services.failing_prefixes.add("/v1/lots/search")
    out = await build_tools(ctx)["search_parking"].ainvoke(SEARCH)
    assert LISTING_ID in out
    assert (
        "\u05d7\u05e0\u05d9\u05d5\u05e0\u05d9\u05dd \u05e6\u05d9\u05d1\u05d5\u05e8\u05d9\u05d9\u05dd"
        in out
        and "\u05dc\u05d0 \u05d6\u05de\u05d9\u05df" in out
    )


async def test_search_parking_both_down_is_an_error_string(
    ctx: AgentContext, mock_services: MockServices
) -> None:
    mock_services.failing_prefixes.update({"/v1/lots", "/v1/listings"})
    out = await build_tools(ctx)["search_parking"].ainvoke(SEARCH)
    assert out.startswith("\u05e9\u05d2\u05d9\u05d0\u05d4")


async def test_search_parking_naive_datetimes_are_treated_as_israel_time(
    ctx: AgentContext, mock_services: MockServices
) -> None:
    args = search_input(start_at="2030-01-02T10:00:00", end_at="2030-01-02T12:00:00")
    await build_tools(ctx)["search_parking"].ainvoke(args)
    query = next(r for r in mock_services.requests if "listings" in r.url.path).url.params
    assert query["start_at"].endswith("+02:00")


async def test_search_parking_bad_datetime_is_error_string(ctx: AgentContext) -> None:
    out = await build_tools(ctx)["search_parking"].ainvoke(
        search_input(start_at="\u05de\u05d7\u05e8")
    )
    assert out.startswith("\u05e9\u05d2\u05d9\u05d0\u05d4")


async def test_tariff_rules_for_unknown_lot_is_not_found_message(ctx: AgentContext) -> None:
    out = await build_tools(ctx)["get_tariff_rules"].ainvoke({"lot_id": "nope"})
    assert (
        out.startswith("\u05e9\u05d2\u05d9\u05d0\u05d4")
        and "\u05dc\u05d0 \u05e0\u05de\u05e6\u05d0" in out
    )


async def test_tariff_rules_includes_the_reported_gis_rate(ctx: AgentContext) -> None:
    out = await build_tools(ctx)["get_tariff_rules"].ainvoke({"lot_id": "lot-near"})
    assert "day tariff: ₪10" in out and "Live public-lots API record" in out


async def test_tariff_rules_does_not_use_rag(ctx: AgentContext) -> None:
    async def broken(
        query: str, source_prefix: str | None = None, require_citations: bool = False
    ) -> RetrievalResult:
        raise RuntimeError("db down")

    ctx.retriever = broken
    out = await build_tools(ctx)["get_tariff_rules"].ainvoke({"lot_id": "lot-near"})
    assert "day tariff: ₪10" in out and "Live public-lots API record" in out


async def test_legal_guidance_returns_sources_and_evidence_limits(ctx: AgentContext) -> None:
    async def legal_retriever(
        query: str, source_prefix: str | None = None, require_citations: bool = False
    ) -> RetrievalResult:
        assert "Ibn Gabirol 100" in query
        assert source_prefix == "legal/"
        return RetrievalResult(
            chunks=[
                RagChunkOut(
                    text="A public lot has a day tariff.",
                    source="lots.md",
                    score=0.99,
                ),
                RagChunkOut(
                    text="An address alone does not establish parking ownership or rental rights.",
                    source="legal/shared-parking-israel.md",
                    score=0.91,
                    citations=["https://www.gov.il/he/service/land_registration_extract/"],
                ),
            ]
        )

    ctx.retriever = legal_retriever
    message = await build_tools(ctx)["search_legal_guidance"].ainvoke(
        {"question": "Can I rent parking at Ibn Gabirol 100?"}
    )
    assert "legal/shared-parking-israel.md" in message
    assert "lots.md" not in message
    assert "registry" in message.lower()
    assert "not a legal determination" in message.lower()
    assert "https://www.gov.il/" in message


async def test_legal_guidance_does_not_guess_without_sources(ctx: AgentContext) -> None:
    async def empty_retriever(
        query: str, source_prefix: str | None = None, require_citations: bool = False
    ) -> RetrievalResult:
        return RetrievalResult()

    ctx.retriever = empty_retriever
    message = await build_tools(ctx)["search_legal_guidance"].ainvoke(
        {"question": "Is this allowed?"}
    )
    assert "No supporting source was found" in message


async def test_get_routine_formats_hebrew_day(ctx: AgentContext) -> None:
    out = await build_tools(ctx)["get_routine"].ainvoke({})
    assert (
        "\u05d9\u05d5\u05dd \u05e8\u05d0\u05e9\u05d5\u05df" in out
        and "08:30" in out
        and "\u05e2\u05d1\u05d5\u05d3\u05d4" in out
    )


async def test_get_routine_empty(ctx: AgentContext, mock_services: MockServices) -> None:
    import httpx

    ctx.transport = httpx.MockTransport(lambda r: httpx.Response(200, json=[]))
    out = await build_tools(ctx)["get_routine"].ainvoke({})
    assert "\u05d0\u05d9\u05df \u05e9\u05d2\u05e8\u05d4" in out


async def test_get_quote_reports_id_total_and_expiry(ctx: AgentContext) -> None:
    out = await build_tools(ctx)["get_quote"].ainvoke(
        {"listing_id": LISTING_ID, "start_at": START, "end_at": END}
    )
    assert "11111111-1111-4111-8111-111111111111" in out and "30" in out


async def test_dizengoff_is_a_known_destination() -> None:
    assert "\u05d3\u05d9\u05d6\u05e0\u05d2\u05d5\u05e3 \u05e1\u05e0\u05d8\u05e8" in TEL_AVIV_PLACES
    lat, lon = TEL_AVIV_PLACES[
        "\u05d3\u05d9\u05d6\u05e0\u05d2\u05d5\u05e3 \u05e1\u05e0\u05d8\u05e8"
    ]
    assert 32.0 < lat < 32.2 and 34.7 < lon < 34.85
    assert len(TEL_AVIV_PLACES) >= 8


@pytest.mark.parametrize("bad", ["../../health", "x?radius_m=1", "a/b", "..", "a b", "x" * 65])
async def test_tariff_rules_rejects_unsafe_lot_id_without_any_request(
    bad: str, ctx: AgentContext, mock_services: MockServices
) -> None:
    out = await build_tools(ctx)["get_tariff_rules"].ainvoke({"lot_id": bad})
    assert out.startswith("\u05e9\u05d2\u05d9\u05d0\u05d4")
    assert mock_services.requests == []


async def test_stale_lot_status_is_not_plain_available(ctx: AgentContext) -> None:
    out = await build_tools(ctx)["search_parking"].ainvoke(SEARCH)
    stale_line = next(line for line in out.splitlines() if "lot-stale" in line)
    assert (
        "\u05e1\u05d8\u05d8\u05d5\u05e1: \u05e4\u05e0\u05d5\u05d9 (\u05dc\u05e4\u05e0\u05d9 25 \u05d3\u05e7\u05d5\u05ea, \u05e0\u05ea\u05d5\u05df \u05dc\u05d0 \u05e2\u05d3\u05db\u05e0\u05d9)"
        in stale_line
    )
    near_line = next(line for line in out.splitlines() if "lot-near" in line)
    assert "\u05e1\u05d8\u05d8\u05d5\u05e1: \u05e4\u05e0\u05d5\u05d9 |" in near_line


async def test_search_parking_passes_explicit_arrival_and_keeps_routing_disabled(
    ctx: AgentContext, mock_services: MockServices
) -> None:
    await build_tools(ctx)["search_parking"].ainvoke(SEARCH)
    req = next(r for r in mock_services.requests if r.url.path == "/v1/lots/search/v2")
    body = json.loads(req.content)
    assert body["arrival_at"] == START
    assert body["exit_at"] == END
    assert body["routing_enabled"] is False
    assert body.get("departure_at") is None


async def test_search_parking_labels_sample_data(
    ctx: AgentContext, mock_services: MockServices
) -> None:
    mock_services.lots = {
        "lots": [{**mock_services.lots["lots"][0], "source": "sample", "freshness_minutes": 1.0}]
    }
    out = await build_tools(ctx)["search_parking"].ainvoke(SEARCH)
    assert "\u05e0\u05ea\u05d5\u05e0\u05d9 \u05d3\u05d5\u05d2\u05de\u05d4" in out
    assert "\u05e0\u05ea\u05d5\u05df \u05e2\u05d3\u05db\u05e0\u05d9" not in out


@pytest.mark.parametrize("is_demo", [True, False])
def test_demo_lot_is_never_presented_as_a_real_public_lot(is_demo: bool) -> None:
    leg = {"status": "unavailable"}
    scores = ("score", "availability_score", "price_score", "drive_score", "walk_score")
    lot = RecommendedLotSchema.model_validate(
        {
            "lot_id": "x",
            "name": "חניון",
            "lat": 32.0,
            "lon": 34.7,
            "distance_m": 100,
            "is_demo": is_demo,
            "driving": leg,
            "walking": leg,
            "price": {"status": "unavailable"},
            "availability": {"tier": "AVAILABLE", "source": "live", "confidence": 1},
            "arrival_prediction": {},
            "ranking": {
                **dict.fromkeys((*scores, "distance_score"), 0),
                **dict.fromkeys(("reasons", "missing", "limitations"), []),
            },
        }
    )
    line = _lot_line(1, lot)
    assert ("[חניון הדמיה, לא חניון אמיתי]" in line) is is_demo
    assert ("[חניון ציבורי]" in line) is not is_demo
