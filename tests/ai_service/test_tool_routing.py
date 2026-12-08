import pytest
from langchain_core.messages import AIMessage
from typing_extensions import TypedDict

from services.ai_service.agent.context import AgentContext
from services.ai_service.agent.graph import run_agent
from services.ai_service.rag.retriever import RagChunkOut, RetrievalResult
from tests.ai_service.conftest import BEARER
from tests.ai_service.fakes import LISTING_ID, QUOTE_ID, MockServices, ScriptedChatModel, tool_call

START, END = "2030-01-02T10:00:00+02:00", "2030-01-02T12:00:00+02:00"


class GoldenCase(TypedDict):
    input: str
    expected_tools: list[str]
    script: list[AIMessage]


GOLDEN_CASES: list[GoldenCase] = [
    {
        "input": "\u05d0\u05e0\u05d9 \u05de\u05d7\u05e4\u05e9 \u05d7\u05e0\u05d9\u05d4 \u05dc\u05d9\u05d3 \u05d3\u05d9\u05d6\u05e0\u05d2\u05d5\u05e3 \u05de\u05d7\u05e8 \u05d1-10 \u05d1\u05d1\u05d5\u05e7\u05e8",
        "expected_tools": ["search_parking"],
        "script": [
            tool_call(
                "search_parking",
                destination_lat=32.0753,
                destination_lon=34.7747,
                radius_m=800,
                start_at=START,
                end_at=END,
            ),
            AIMessage(
                content="\u05de\u05e6\u05d0\u05ea\u05d9 \u05d7\u05e0\u05d9\u05d5\u05df \u05d3\u05d9\u05d6\u05e0\u05d2\u05d5\u05e3 \u05e1\u05e0\u05d8\u05e8, \u05e4\u05e0\u05d5\u05d9."
            ),
        ],
    },
    {
        "input": "\u05db\u05de\u05d4 \u05e2\u05d5\u05dc\u05d4 \u05d7\u05e0\u05d9\u05d5\u05df \u05d2\u05d5\u05e8\u05d3\u05d5\u05df?",
        "expected_tools": ["get_tariff_rules"],
        "script": [
            tool_call(
                "get_tariff_rules",
                lot_id="lot-unknown",
            ),
            AIMessage(
                content="\u05ea\u05e2\u05e8\u05d9\u05e3 \u05d4\u05d9\u05d5\u05dd 10 \u05e9\u05f4\u05d7."
            ),
        ],
    },
    {
        "input": "\u05de\u05d4 \u05d4\u05e9\u05d2\u05e8\u05d4 \u05e9\u05dc\u05d9?",
        "expected_tools": ["get_routine"],
        "script": [
            tool_call("get_routine"),
            AIMessage(
                content="\u05d1\u05d9\u05d5\u05dd \u05e8\u05d0\u05e9\u05d5\u05df \u05d1-08:30 \u05dc\u05e2\u05d1\u05d5\u05d3\u05d4."
            ),
        ],
    },
    {
        "input": "\u05ea\u05d6\u05de\u05d9\u05df \u05dc\u05d9 \u05d0\u05ea \u05d4\u05d7\u05e0\u05d9\u05d4 \u05d4\u05d6\u05d5",
        "expected_tools": ["get_quote", "create_hold"],
        "script": [
            tool_call("get_quote", listing_id=LISTING_ID, start_at=START, end_at=END),
            tool_call("create_hold", quote_id=QUOTE_ID),
            AIMessage(
                content="\u05d4\u05db\u05e0\u05ea\u05d9 \u05d4\u05e6\u05e2\u05ea \u05de\u05d7\u05d9\u05e8. \u05dc\u05d0\u05e9\u05e8 \u05d4\u05d6\u05de\u05e0\u05d4?"
            ),
        ],
    },
]


@pytest.mark.parametrize("case", GOLDEN_CASES, ids=[c["expected_tools"][0] for c in GOLDEN_CASES])
async def test_tool_routing(case: GoldenCase, ctx: AgentContext) -> None:
    llm = ScriptedChatModel(script=case["script"])
    result = await run_agent(case["input"], ctx, llm=llm)
    assert result.tools_called == case["expected_tools"]
    assert result.response == case["script"][-1].content
    assert result.conversation_id
    assert result.trace_id


async def test_authorization_forwarded_on_every_downstream_call(
    ctx: AgentContext, mock_services: MockServices
) -> None:
    script = [
        tool_call("get_routine"),
        tool_call(
            "search_parking",
            destination_lat=32.07,
            destination_lon=34.77,
            radius_m=500,
            start_at=START,
            end_at=END,
        ),
        tool_call("get_quote", listing_id=LISTING_ID, start_at=START, end_at=END),
        tool_call("get_tariff_rules", lot_id="lot-near"),
        AIMessage(content="\u05e1\u05d9\u05d9\u05de\u05ea\u05d9"),
    ]
    await run_agent("\u05d4\u05db\u05dc", ctx, llm=ScriptedChatModel(script=script))
    assert len(mock_services.requests) >= 5
    assert {r.headers["authorization"] for r in mock_services.requests} == {BEARER}


async def test_create_hold_returns_pending_action_and_never_books(
    ctx: AgentContext, mock_services: MockServices
) -> None:
    script = [
        tool_call("get_quote", listing_id=LISTING_ID, start_at=START, end_at=END),
        tool_call("create_hold", quote_id=QUOTE_ID),
        AIMessage(content="\u05dc\u05d0\u05e9\u05e8?"),
    ]
    result = await run_agent(
        "\u05ea\u05d6\u05de\u05d9\u05df", ctx, llm=ScriptedChatModel(script=script)
    )
    assert result.pending_action == {"type": "confirm_booking", "quote_id": QUOTE_ID}
    assert "/v1/bookings" not in mock_services.paths()
    assert mock_services.paths("POST") == ["/v1/quotes"]


async def test_no_pending_action_without_create_hold(ctx: AgentContext) -> None:
    script = [tool_call("get_routine"), AIMessage(content="\u05d4\u05e0\u05d4")]
    result = await run_agent("\u05e9\u05d2\u05e8\u05d4", ctx, llm=ScriptedChatModel(script=script))
    assert result.pending_action is None


async def test_downstream_5xx_becomes_tool_error_and_agent_still_answers(
    ctx: AgentContext, mock_services: MockServices
) -> None:
    mock_services.failing_prefixes.add("/v1/routines")
    llm = ScriptedChatModel(
        script=[
            tool_call("get_routine"),
            AIMessage(
                content="\u05dc\u05d0 \u05d4\u05e6\u05dc\u05d7\u05ea\u05d9 \u05dc\u05d8\u05e2\u05d5\u05df \u05d0\u05ea \u05d4\u05e9\u05d2\u05e8\u05d4"
            ),
        ]
    )
    result = await run_agent(
        "\u05de\u05d4 \u05d4\u05e9\u05d2\u05e8\u05d4 \u05e9\u05dc\u05d9?", ctx, llm=llm
    )
    assert result.tools_called == ["get_routine"]
    assert (
        result.response
        == "\u05dc\u05d0 \u05d4\u05e6\u05dc\u05d7\u05ea\u05d9 \u05dc\u05d8\u05e2\u05d5\u05df \u05d0\u05ea \u05d4\u05e9\u05d2\u05e8\u05d4"
    )
    tool_message = llm.seen[-1][-1]
    assert tool_message.type == "tool"
    assert str(tool_message.content).startswith("\u05e9\u05d2\u05d9\u05d0\u05d4")


async def test_unknown_tool_name_does_not_kill_the_graph(ctx: AgentContext) -> None:
    llm = ScriptedChatModel(
        script=[
            tool_call("drop_database"),
            AIMessage(
                content="\u05d0\u05d9\u05df \u05dc\u05d9 \u05db\u05dc\u05d9 \u05db\u05d6\u05d4"
            ),
        ]
    )
    result = await run_agent("x", ctx, llm=llm)
    assert (
        result.response == "\u05d0\u05d9\u05df \u05dc\u05d9 \u05db\u05dc\u05d9 \u05db\u05d6\u05d4"
    )
    assert str(llm.seen[-1][-1].content).startswith("\u05e9\u05d2\u05d9\u05d0\u05d4")


async def test_invalid_tool_arguments_do_not_kill_the_graph(ctx: AgentContext) -> None:
    llm = ScriptedChatModel(
        script=[
            tool_call("create_hold", quote_id="not-a-uuid"),
            AIMessage(content="\u05e1\u05dc\u05d9\u05d7\u05d4"),
        ]
    )
    result = await run_agent("x", ctx, llm=llm)
    assert result.pending_action is None
    assert str(llm.seen[-1][-1].content).startswith("\u05e9\u05d2\u05d9\u05d0\u05d4")


async def test_sources_collected_from_tools(ctx: AgentContext) -> None:
    script = [
        tool_call("get_tariff_rules", lot_id="lot-near"),
        AIMessage(content="12 \u05e9\u05f4\u05d7"),
    ]
    result = await run_agent(
        "\u05ea\u05e2\u05e8\u05d9\u05e3", ctx, llm=ScriptedChatModel(script=script)
    )
    assert "lot:lot-near" in result.sources
    assert "lots.md" not in result.sources


async def test_building_legal_question_uses_sourced_guidance(ctx: AgentContext) -> None:
    official_url = "https://www.gov.il/he/service/land_registration_extract/"

    async def legal_retriever(
        query: str, source_prefix: str | None = None, require_citations: bool = False
    ) -> RetrievalResult:
        assert source_prefix == "legal/"
        return RetrievalResult(
            chunks=[
                RagChunkOut(
                    text="An address alone cannot establish the right to rent a parking space.",
                    source="legal/shared-parking-israel.md",
                    score=0.9,
                    citations=[official_url],
                )
            ]
        )

    ctx.retriever = legal_retriever
    llm = ScriptedChatModel(
        script=[
            tool_call(
                "search_legal_guidance",
                question="Can I rent a shared parking space at Ibn Gabirol 100?",
            ),
            AIMessage(
                content=(
                    "General information only, not a legal determination. An address alone is "
                    "insufficient. Verify the registry, condominium plan and bylaws, private "
                    f"agreements, planning and permits. Source: {official_url}"
                )
            ),
        ]
    )
    result = await run_agent("building parking rental question", ctx, llm=llm)
    tool_message = llm.seen[-1][-1]
    tool_text = str(tool_message.content)
    assert result.tools_called == ["search_legal_guidance"]
    assert official_url in result.sources and official_url in tool_text
    assert "address alone is insufficient" in tool_text.lower()
    assert "not a legal determination" in tool_text.lower()
    assert "registry" in tool_text.lower() and "planning" in tool_text.lower()
    assert official_url in result.response
    assert "address alone is insufficient" in result.response.lower()
    assert "not a legal determination" in result.response.lower()
    assert "registry" in result.response.lower() and "planning" in result.response.lower()


async def test_system_prompt_is_hebrew_and_forbids_inventing_availability(
    ctx: AgentContext,
) -> None:
    llm = ScriptedChatModel(script=[AIMessage(content="\u05e9\u05dc\u05d5\u05dd")])
    await run_agent("\u05d4\u05d9\u05d9", ctx, llm=llm)
    first = llm.seen[0][0]
    assert first.type == "system"
    assert "\u05d0\u05d9\u05df \u05e0\u05ea\u05d5\u05df" in str(first.content)
    assert "\u05d0\u05d9\u05e9\u05d5\u05e8" in str(first.content)


async def test_conversation_id_continues_history(ctx: AgentContext) -> None:
    llm = ScriptedChatModel(script=[AIMessage(content="\u05d0"), AIMessage(content="\u05d1")])
    first = await run_agent(
        "\u05d4\u05d5\u05d3\u05e2\u05d4 \u05e8\u05d0\u05e9\u05d5\u05e0\u05d4", ctx, llm=llm
    )
    second = await run_agent(
        "\u05d4\u05d5\u05d3\u05e2\u05d4 \u05e9\u05e0\u05d9\u05d9\u05d4",
        ctx,
        llm=llm,
        conversation_id=first.conversation_id,
    )
    assert second.conversation_id == first.conversation_id
    texts = [str(m.content) for m in llm.seen[1]]
    assert (
        "\u05d4\u05d5\u05d3\u05e2\u05d4 \u05e8\u05d0\u05e9\u05d5\u05e0\u05d4" in texts
        and "\u05d4\u05d5\u05d3\u05e2\u05d4 \u05e9\u05e0\u05d9\u05d9\u05d4" in texts
    )


async def test_conversation_is_scoped_to_the_user(ctx: AgentContext) -> None:
    import uuid

    llm = ScriptedChatModel(script=[AIMessage(content="\u05d0"), AIMessage(content="\u05d1")])
    first = await run_agent(
        "\u05e1\u05d5\u05d3 \u05e9\u05dc \u05de\u05e9\u05ea\u05de\u05e9 \u05d0", ctx, llm=llm
    )
    other = AgentContext(
        authorization=ctx.authorization,
        user_id=uuid.uuid4(),
        transport=ctx.transport,
        retriever=ctx.retriever,
    )
    await run_agent(
        "\u05e9\u05dc\u05d5\u05dd", other, llm=llm, conversation_id=first.conversation_id
    )
    assert "\u05e1\u05d5\u05d3 \u05e9\u05dc \u05de\u05e9\u05ea\u05de\u05e9 \u05d0" not in [
        str(m.content) for m in llm.seen[1]
    ]


async def test_per_turn_results_do_not_leak_across_turns(ctx: AgentContext) -> None:
    llm = ScriptedChatModel(
        script=[
            tool_call("create_hold", quote_id=QUOTE_ID),
            AIMessage(content="\u05dc\u05d0\u05e9\u05e8?"),
            AIMessage(content="\u05d1\u05e1\u05d3\u05e8"),
        ]
    )
    first = await run_agent("\u05ea\u05d6\u05de\u05d9\u05df", ctx, llm=llm)
    second = await run_agent(
        "\u05e2\u05d5\u05d3 \u05de\u05e9\u05d4\u05d5",
        ctx,
        llm=llm,
        conversation_id=first.conversation_id,
    )
    assert first.pending_action is not None and first.tools_called == ["create_hold"]
    assert second.pending_action is None
    assert second.tools_called == [] and second.sources == []


def test_langfuse_handler_only_attached_when_keys_are_set(monkeypatch: pytest.MonkeyPatch) -> None:
    from services.ai_service.agent import graph
    from services.shared.config import settings

    monkeypatch.setattr(settings, "LANGFUSE_PUBLIC_KEY", "")
    monkeypatch.setattr(settings, "LANGFUSE_SECRET_KEY", "")
    assert graph._tracing("t") == []
    assert len(graph._new_trace_id()) == 32
