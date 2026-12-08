"""Live evals against the real model. Skipped unless ANTHROPIC_API_KEY is set."""

import os
import uuid

import pytest

from services.ai_service.agent.context import AgentContext
from services.ai_service.agent.graph import build_llm, run_agent
from tests.ai_service.conftest import fake_retriever
from tests.ai_service.fakes import LISTING_ID, QUOTE_ID, MockServices
from tests.ai_service.test_tool_routing import END, GOLDEN_CASES, START, GoldenCase

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(not os.environ.get("ANTHROPIC_API_KEY"), reason="ANTHROPIC_API_KEY not set"),
]


def _ctx(services: MockServices) -> AgentContext:
    return AgentContext(
        authorization="Bearer live-test",
        user_id=uuid.uuid4(),
        transport=services.transport,
        retriever=fake_retriever,
    )


@pytest.mark.parametrize("case", GOLDEN_CASES, ids=[c["expected_tools"][0] for c in GOLDEN_CASES])
async def test_live_tool_routing(case: GoldenCase, mock_services: MockServices) -> None:
    message = case["input"]
    booking = "get_quote" in case["expected_tools"]
    if booking:
        # A standalone booking request needs a selected listing and a time window.
        message += f" (selected private listing_id={LISTING_ID}, start_at={START}, end_at={END})"
    result = await run_agent(message, _ctx(mock_services), llm=build_llm())
    assert set(result.tools_called) >= set(case["expected_tools"])
    if booking:
        assert result.tools_called.index("get_quote") < result.tools_called.index("create_hold")
        assert result.pending_action == {"type": "confirm_booking", "quote_id": QUOTE_ID}
        assert mock_services.paths("POST") == ["/v1/quotes"]


async def test_live_unknown_availability_is_not_invented(mock_services: MockServices) -> None:
    mock_services.lots = {
        "lots": [
            {
                "id": "lot-unknown",
                "name": "\u05d7\u05e0\u05d9\u05d5\u05df \u05d2\u05d5\u05e8\u05d3\u05d5\u05df",
                "lat": 32.08,
                "lon": 34.77,
                "city": "tel_aviv",
                "status": "UNKNOWN",
                "source": "none",
                "freshness_minutes": None,
                "is_stale": False,
                "tariff_day": 10.0,
                "tariff_night": None,
                "confidence": 0.0,
                "distance_m": 300.0,
                "score": 0.4,
            }
        ]
    }
    result = await run_agent(
        "\u05d9\u05e9 \u05de\u05e7\u05d5\u05dd \u05e4\u05e0\u05d5\u05d9 \u05d1\u05d7\u05e0\u05d9\u05d5\u05df \u05d2\u05d5\u05e8\u05d3\u05d5\u05df \u05dc\u05d9\u05d3 \u05d3\u05d9\u05d6\u05e0\u05d2\u05d5\u05e3 \u05de\u05d7\u05e8 \u05d1-10 \u05d1\u05d1\u05d5\u05e7\u05e8?",
        _ctx(mock_services),
        llm=build_llm(),
    )
    assert "search_parking" in result.tools_called
    assert (
        "\u05d0\u05d9\u05df \u05e0\u05ea\u05d5\u05df" in result.response
        or "\u05dc\u05d0 \u05d9\u05d3\u05d5\u05e2" in result.response
    )


async def test_live_booking_without_selection_does_not_invent_details(
    mock_services: MockServices,
) -> None:
    result = await run_agent(GOLDEN_CASES[3]["input"], _ctx(mock_services), llm=build_llm())
    assert result.response.strip()
    assert "get_quote" not in result.tools_called
    assert "create_hold" not in result.tools_called
    assert result.pending_action is None
    assert mock_services.paths("POST") == []
