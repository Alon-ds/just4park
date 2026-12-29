import asyncio
import logging
import operator
import uuid
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import datetime
from typing import Annotated, Any, TypedDict
from zoneinfo import ZoneInfo

from langchain_anthropic import ChatAnthropic
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

from services.ai_service.agent.context import AgentContext
from services.ai_service.agent.places import TEL_AVIV_PLACES
from services.ai_service.agent.prompts import build_system_prompt
from services.ai_service.agent.tools import ERROR_PREFIX, build_tools
from services.shared.config import settings

logger = logging.getLogger(__name__)

MAX_GRAPH_STEPS = 16  # agent<->tools round trips are bounded, a looping model cannot run away
TOOL_TIMEOUT_S = 30  # per-tool execution timeout
MAX_CONSECUTIVE_ERRORS = 3  # stop tool loop after N consecutive error rounds
LLM_TIMEOUT_S = 60
ISRAEL_TZ = ZoneInfo("Asia/Jerusalem")

MAX_HISTORY_MESSAGES = 20  # messages shown to the LLM per call (the checkpoint keeps all)
MAX_THREADS = 500  # conversations kept in memory; least recently used are evicted

# One process-wide in-memory checkpointer: conversation_id -> LangGraph thread (lost on restart).
_checkpointer = InMemorySaver()
_threads: OrderedDict[str, None] = OrderedDict()  # LRU order of thread ids
_thread_locks: dict[str, asyncio.Lock] = {}  # per-conversation concurrency guard


def _touch_thread(thread_id: str) -> None:
    """Mark a conversation as the most recently used. When there are too many conversations in
    memory, the oldest one is dropped (with its saved state and lock).
    """
    _threads[thread_id] = None
    _threads.move_to_end(thread_id)
    while len(_threads) > MAX_THREADS:
        evicted, _ = _threads.popitem(last=False)
        _checkpointer.delete_thread(evicted)
        _thread_locks.pop(evicted, None)


def _thread_lock(thread_id: str) -> asyncio.Lock:
    """The lock of a conversation, created when needed, so only one turn of a conversation runs at
    a time.
    """
    lock = _thread_locks.get(thread_id)
    if lock is None:
        lock = asyncio.Lock()
        _thread_locks[thread_id] = lock
    return lock


def trim_messages_window(messages: list[BaseMessage]) -> list[BaseMessage]:
    """Choose which messages the model sees: the last 20 (MAX_HISTORY_MESSAGES), starting from a
    message of the user.

    Starting at a user message makes sure a tool request is never separated from its tool reply. The
    full history stays saved; only the model's view is cut.
    """
    if len(messages) <= MAX_HISTORY_MESSAGES:
        return messages
    start = len(messages) - MAX_HISTORY_MESSAGES
    for i in range(start, len(messages)):
        if isinstance(messages[i], HumanMessage):
            return messages[i:]
    for i in range(start - 1, -1, -1):  # one very long turn: keep all of it
        if isinstance(messages[i], HumanMessage):
            return messages[i:]
    return messages


def _dangling_tool_replies(messages: list[BaseMessage]) -> list[ToolMessage]:
    """Create empty replies for tool calls that never got an answer (for example after a step-limit
    stop).

    The model needs every tool call to have a reply, or the next turn would fail.
    """
    answered = {m.tool_call_id for m in messages if isinstance(m, ToolMessage)}
    return [
        ToolMessage(
            content=f"{ERROR_PREFIX}: \u05d4\u05e7\u05e8\u05d9\u05d0\u05d4 \u05dc\u05db\u05dc\u05d9 \u05d1\u05d5\u05d8\u05dc\u05d4",
            tool_call_id=call["id"],
            name=call["name"],
        )
        for m in messages
        if isinstance(m, AIMessage)
        for call in m.tool_calls
        if call["id"] not in answered
    ]


class AgentState(TypedDict):
    """The state carried through the agent graph: the messages, the sources and tool names used, a
    pending action for the user to confirm, and the count of consecutive error rounds.
    """

    messages: Annotated[list[BaseMessage], add_messages]
    sources: Annotated[list[str], operator.add]
    tool_calls: Annotated[list[str], operator.add]  # names, in call order
    pending_action: dict[str, Any] | None
    consecutive_errors: int  # counts rounds where every tool returned an error


@dataclass
class AgentResult:
    """The result of one turn: the reply text, the sources, the tools called, the trace and
    conversation ids, and a pending action.
    """

    response: str
    sources: list[str] = field(default_factory=list)
    tools_called: list[str] = field(default_factory=list)
    trace_id: str = ""
    conversation_id: str = ""
    pending_action: dict[str, Any] | None = None


def build_llm() -> BaseChatModel:
    """Create the Anthropic chat model with the configured model name, a 60-second timeout, one
    retry and a 1024-token limit.
    """
    return ChatAnthropic(  # type: ignore[call-arg]
        model_name=settings.ANTHROPIC_MODEL,
        api_key=settings.ANTHROPIC_API_KEY,  # type: ignore[arg-type]
        timeout=LLM_TIMEOUT_S,
        max_retries=1,
        max_tokens=1024,
    )


def _text(message: BaseMessage) -> str:
    """The plain text of a model message (joins the text blocks when the content is a list)."""
    content = message.content
    if isinstance(content, str):
        return content
    return "".join(
        block.get("text", "") if isinstance(block, dict) else str(block) for block in content
    )


def build_graph(llm: BaseChatModel, ctx: AgentContext) -> Any:
    """Build the agent: a loop of the model and its tools. The model answers or asks for tools, the
    tools run (each with a timeout), and the loop ends with an answer. After three rounds in
    which every tool failed, it stops with a fallback reply.
    """
    tools = build_tools(ctx)
    bound = llm.bind_tools(list(tools.values()))

    async def agent(state: AgentState) -> dict[str, Any]:
        """The model step: send the system prompt and the recent messages to the model and return
        its reply.
        """
        now = datetime.now(ISRAEL_TZ)
        system = SystemMessage(build_system_prompt(now, TEL_AVIV_PLACES))
        reply = await bound.ainvoke([system, *trim_messages_window(state["messages"])])
        return {"messages": [reply]}

    async def run_tools(state: AgentState) -> dict[str, Any]:
        """The tools step: run every tool the model asked for (with a timeout, and unknown or
        failing tools turned into error messages), collect the sources and any pending action,
        and count rounds in which all tools failed.
        """
        last = state["messages"][-1]
        assert isinstance(last, AIMessage)
        out_messages: list[BaseMessage] = []
        sources: list[str] = []
        names: list[str] = []
        pending: dict[str, Any] | None = None
        all_errors = True
        for call in last.tool_calls:
            names.append(call["name"])
            tool = tools.get(call["name"])
            artifact: dict[str, Any]
            if tool is None:
                content, artifact = (
                    f"{ERROR_PREFIX}: \u05db\u05dc\u05d9 \u05dc\u05d0 \u05de\u05d5\u05db\u05e8 '{call['name']}'",
                    {},
                )
            else:
                try:
                    message = await asyncio.wait_for(tool.ainvoke(call), timeout=TOOL_TIMEOUT_S)
                    content = str(message.content)
                    artifact = message.artifact or {}
                    if not content.startswith(ERROR_PREFIX):
                        all_errors = False
                except TimeoutError:
                    logger.warning("tool %s timed out after %ss", call["name"], TOOL_TIMEOUT_S)
                    content, artifact = (
                        f"{ERROR_PREFIX}: \u05d4\u05db\u05dc\u05d9 \u05dc\u05d0 \u05d4\u05e1\u05e4\u05d9\u05e7 \u05dc\u05d4\u05d2\u05d9\u05d1 \u05d1\u05d6\u05de\u05df",
                        {},
                    )
                except Exception:
                    logger.warning("tool %s rejected its arguments", call["name"], exc_info=True)
                    content, artifact = (
                        f"{ERROR_PREFIX}: \u05d4\u05d0\u05e8\u05d2\u05d5\u05de\u05e0\u05d8\u05d9\u05dd \u05e9\u05dc \u05d4\u05db\u05dc\u05d9 \u05d0\u05d9\u05e0\u05dd \u05ea\u05e7\u05d9\u05e0\u05d9\u05dd",
                        {},
                    )
            sources.extend(artifact.get("sources", []))
            pending = artifact.get("pending_action") or pending
            out_messages.append(
                ToolMessage(content=content, tool_call_id=call["id"], name=call["name"])
            )
        prev_errors = state.get("consecutive_errors", 0)
        error_count = (prev_errors + 1) if all_errors else 0
        update: dict[str, Any] = {
            "messages": out_messages,
            "sources": sources,
            "tool_calls": names,
            "consecutive_errors": error_count,
        }
        if pending is not None:
            update["pending_action"] = pending
        return update

    def route(state: AgentState) -> str:
        """Decide the next step: finish when the model did not ask for tools, go to the fallback
        after too many failed rounds, otherwise run the tools.
        """
        last = state["messages"][-1]
        if not (isinstance(last, AIMessage) and last.tool_calls):
            return END
        if state.get("consecutive_errors", 0) >= MAX_CONSECUTIVE_ERRORS:
            logger.warning(
                "breaking tool loop after %d consecutive error rounds", MAX_CONSECUTIVE_ERRORS
            )
            return "fallback"
        return "tools"

    async def fallback(state: AgentState) -> dict[str, Any]:
        """Provide a nonempty reply when the tool loop is broken by consecutive errors."""
        last = state["messages"][-1]
        repairs: list[BaseMessage] = []
        if isinstance(last, AIMessage) and last.tool_calls:
            repairs = [
                ToolMessage(
                    content=f"{ERROR_PREFIX}: \u05d4\u05e7\u05e8\u05d9\u05d0\u05d4 \u05dc\u05db\u05dc\u05d9 \u05d1\u05d5\u05d8\u05dc\u05d4",
                    tool_call_id=call["id"],
                    name=call["name"],
                )
                for call in last.tool_calls
            ]
        fallback_msg = AIMessage(
            content="\u05dc\u05d0 \u05d4\u05e6\u05dc\u05d7\u05ea\u05d9 \u05dc\u05d1\u05e6\u05e2 \u05d0\u05ea \u05d4\u05e4\u05e2\u05d5\u05dc\u05d4. \u05e0\u05e1\u05d4 \u05e9\u05d5\u05d1 \u05de\u05d0\u05d5\u05d7\u05e8 \u05d9\u05d5\u05ea\u05e8."
        )
        return {"messages": [*repairs, fallback_msg]}

    graph = StateGraph(AgentState)
    graph.add_node("agent", agent)
    graph.add_node("tools", run_tools)
    graph.add_node("fallback", fallback)
    graph.add_edge(START, "agent")
    graph.add_conditional_edges(
        "agent", route, {"tools": "tools", "fallback": "fallback", END: END}
    )
    graph.add_edge("tools", "agent")
    graph.add_edge("fallback", END)
    return graph.compile(checkpointer=_checkpointer)


def _tracing(trace_id: str) -> list[Any]:
    """Langfuse callback, only when keys are configured; tracing must never break a request."""
    if not (settings.LANGFUSE_PUBLIC_KEY and settings.LANGFUSE_SECRET_KEY):
        return []
    try:
        from langfuse import Langfuse
        from langfuse.langchain import CallbackHandler

        Langfuse(
            public_key=settings.LANGFUSE_PUBLIC_KEY,
            secret_key=settings.LANGFUSE_SECRET_KEY,
            host=settings.LANGFUSE_HOST,
        )
        return [
            CallbackHandler(
                public_key=settings.LANGFUSE_PUBLIC_KEY, trace_context={"trace_id": trace_id}
            )
        ]
    except Exception:
        logger.warning("langfuse tracing disabled", exc_info=True)
        return []


def _new_trace_id() -> str:
    """A new trace id: from Langfuse when it is configured, otherwise a random id."""
    if settings.LANGFUSE_PUBLIC_KEY and settings.LANGFUSE_SECRET_KEY:
        try:
            from langfuse import Langfuse

            return Langfuse.create_trace_id()
        except Exception:
            logger.warning("langfuse trace id unavailable", exc_info=True)
    return uuid.uuid4().hex


async def run_agent(
    message: str,
    ctx: AgentContext,
    llm: BaseChatModel | None = None,
    conversation_id: str | None = None,
) -> AgentResult:
    """Run one turn of the conversation: the user's message goes in, the assistant's answer comes out.

    The conversation is saved under "<user id>:<conversation id>", so a user who guesses another
    conversation id still cannot read someone else's history. Only one turn of a conversation runs
    at a time. The loop is limited to 16 steps. The result contains only the sources and tools of
    this turn. If the model or the graph fails, it raises an error, and the route turns it into
    AI_UNAVAILABLE.
    """
    conversation_id = conversation_id or uuid.uuid4().hex
    trace_id = _new_trace_id()
    graph = build_graph(llm or build_llm(), ctx)
    config: RunnableConfig = {
        # scoped by user so a guessed conversation_id cannot read another user's history
        "configurable": {"thread_id": f"{ctx.user_id}:{conversation_id}"},
        "recursion_limit": MAX_GRAPH_STEPS,
        "callbacks": _tracing(trace_id),
    }
    # sources/tool_calls accumulate in the checkpointed thread; report only this turn's share
    thread_id = config["configurable"]["thread_id"]
    _touch_thread(thread_id)
    async with _thread_lock(thread_id):
        prior = (await graph.aget_state(config)).values
        seen_sources, seen_calls = len(prior.get("sources", [])), len(prior.get("tool_calls", []))
        repairs = _dangling_tool_replies(prior.get("messages", []))
        state = await graph.ainvoke(
            {
                "messages": [*repairs, HumanMessage(message)],
                "sources": [],
                "tool_calls": [],
                "pending_action": None,
                "consecutive_errors": 0,
            },
            config,
        )
    return AgentResult(
        response=_text(state["messages"][-1]),
        sources=list(dict.fromkeys(state["sources"][seen_sources:])),
        tools_called=state["tool_calls"][seen_calls:],
        trace_id=trace_id,
        conversation_id=conversation_id,
        pending_action=state["pending_action"],
    )
