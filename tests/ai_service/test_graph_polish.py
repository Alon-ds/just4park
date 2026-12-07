import pytest
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from langgraph.errors import GraphRecursionError

from services.ai_service.agent import graph as graph_mod
from services.ai_service.agent.context import AgentContext
from services.ai_service.agent.graph import run_agent
from tests.ai_service.fakes import QUOTE_ID, ScriptedChatModel, tool_call


def test_build_llm_omits_unsupported_temperature(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}

    def fake_chat_anthropic(**kwargs: object) -> ScriptedChatModel:
        captured.update(kwargs)
        return ScriptedChatModel(script=[])

    monkeypatch.setattr(graph_mod, "ChatAnthropic", fake_chat_anthropic)

    graph_mod.build_llm()

    assert "temperature" not in captured


def _unanswered_tool_calls(messages: list[BaseMessage]) -> set[str]:
    answered = {m.tool_call_id for m in messages if isinstance(m, ToolMessage)}
    return {
        call["id"]
        for m in messages
        if isinstance(m, AIMessage)
        for call in m.tool_calls
        if call["id"] is not None
        if call["id"] not in answered
    }


async def test_pending_action_survives_later_tool_rounds(ctx: AgentContext) -> None:
    llm = ScriptedChatModel(
        script=[
            tool_call("create_hold", quote_id=QUOTE_ID),
            tool_call("get_routine"),
            AIMessage(content="\u05dc\u05d0\u05e9\u05e8?"),
        ]
    )
    result = await run_agent("\u05ea\u05d6\u05de\u05d9\u05df", ctx, llm=llm)
    assert result.pending_action == {"type": "confirm_booking", "quote_id": QUOTE_ID}


async def test_pending_action_does_not_leak_into_next_turn(ctx: AgentContext) -> None:
    first = ScriptedChatModel(
        script=[
            tool_call("create_hold", quote_id=QUOTE_ID),
            AIMessage(content="\u05dc\u05d0\u05e9\u05e8?"),
        ]
    )
    r1 = await run_agent("\u05ea\u05d6\u05de\u05d9\u05df", ctx, llm=first, conversation_id="c1")
    assert r1.pending_action is not None
    second = ScriptedChatModel(script=[AIMessage(content="\u05d1\u05e1\u05d3\u05e8")])
    r2 = await run_agent("\u05e2\u05d6\u05d5\u05d1", ctx, llm=second, conversation_id="c1")
    assert r2.pending_action is None


async def test_dangling_tool_calls_repaired_after_recursion_abort(
    ctx: AgentContext, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(graph_mod, "MAX_GRAPH_STEPS", 15)  # abort lands right after an agent step
    looping = ScriptedChatModel(script=[tool_call("get_routine") for _ in range(40)])
    with pytest.raises(GraphRecursionError):
        await run_agent("\u05ea\u05ea\u05e2\u05e1\u05e7", ctx, llm=looping, conversation_id="loop")

    llm = ScriptedChatModel(
        script=[
            AIMessage(
                content="\u05e1\u05dc\u05d9\u05d7\u05d4, \u05e0\u05e0\u05e1\u05d4 \u05e9\u05d5\u05d1"
            )
        ]
    )
    result = await run_agent(
        "\u05e9\u05dc\u05d5\u05dd \u05e9\u05d5\u05d1", ctx, llm=llm, conversation_id="loop"
    )
    assert (
        result.response
        == "\u05e1\u05dc\u05d9\u05d7\u05d4, \u05e0\u05e0\u05e1\u05d4 \u05e9\u05d5\u05d1"
    )
    shown = llm.seen[0]
    assert not _unanswered_tool_calls(shown)
    assert any(
        isinstance(m, ToolMessage) and "\u05d1\u05d5\u05d8\u05dc" in str(m.content) for m in shown
    )
    assert isinstance(shown[-1], HumanMessage)


def _conversation(turns: int) -> list[BaseMessage]:
    messages: list[BaseMessage] = []
    for i in range(turns):
        messages.append(HumanMessage(f"q{i}"))
        call = tool_call("get_routine")
        messages.append(call)
        messages.append(
            ToolMessage(content="ok", tool_call_id=call.tool_calls[0]["id"], name="get_routine")
        )
        messages.append(AIMessage(content=f"a{i}"))
    return messages


def test_window_is_bounded_starts_at_human_and_keeps_pairs() -> None:
    messages = _conversation(30)  # 120 messages
    for pad in range(4):  # every alignment of the cut within a turn
        window = graph_mod.trim_messages_window([AIMessage(content="p")] * pad + messages)
        assert len(window) <= graph_mod.MAX_HISTORY_MESSAGES
        assert isinstance(window[0], HumanMessage)
        assert not _unanswered_tool_calls(window)
        assert not any(
            isinstance(m, ToolMessage)
            and m.tool_call_id
            not in {c["id"] for a in window if isinstance(a, AIMessage) for c in a.tool_calls}
            for m in window
        )


def test_window_keeps_short_history_untouched() -> None:
    messages = _conversation(2)
    assert graph_mod.trim_messages_window(messages) == messages


async def test_llm_sees_only_a_window_of_a_long_conversation(ctx: AgentContext) -> None:
    llm = ScriptedChatModel(script=[AIMessage(content=f"a{i}") for i in range(30)])
    for i in range(30):
        await run_agent(f"q{i}", ctx, llm=llm, conversation_id="long")
    last = llm.seen[-1]
    assert len(last) <= graph_mod.MAX_HISTORY_MESSAGES + 1  # + system prompt
    assert last[-1].content == "q29"


async def test_thread_count_is_capped_lru(
    ctx: AgentContext, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(graph_mod, "MAX_THREADS", 2)
    graph_mod._threads.clear()
    for cid in ("t1", "t2", "t1", "t3"):  # t1 is touched again, so t2 is the LRU victim
        await run_agent(
            "hi", ctx, llm=ScriptedChatModel(script=[AIMessage(content="x")]), conversation_id=cid
        )

    def stored(cid: str) -> bool:
        key = f"{ctx.user_id}:{cid}"
        return key in graph_mod._checkpointer.storage

    assert stored("t1") and stored("t3") and not stored("t2")
