import asyncio
import logging
from typing import Any

import httpx
from fastapi import APIRouter, Depends, Request
from langchain_core.language_models import BaseChatModel
from pydantic import BaseModel, Field

from services.ai_service.agent.context import AgentContext, Retriever
from services.ai_service.agent.graph import build_llm, run_agent
from services.ai_service.rag.retriever import retrieve
from services.shared.auth import get_current_user
from services.shared.config import settings
from services.shared.errors import AppError
from services.shared.models import User

logger = logging.getLogger(__name__)

AI_UNAVAILABLE = "AI_UNAVAILABLE"
AI_UNAVAILABLE_MESSAGE = "\u05d4\u05e2\u05d5\u05d6\u05e8 \u05d4\u05d7\u05db\u05dd \u05d0\u05d9\u05e0\u05d5 \u05d6\u05de\u05d9\u05df \u05db\u05e8\u05d2\u05e2. \u05d0\u05e4\u05e9\u05e8 \u05dc\u05d4\u05e9\u05ea\u05de\u05e9 \u05d1\u05d7\u05d9\u05e4\u05d5\u05e9 \u05d4\u05d7\u05e0\u05d9\u05d4 \u05d4\u05e8\u05d2\u05d9\u05dc \u05d1\u05de\u05e7\u05d5\u05dd."

router = APIRouter(prefix="/v1/assistant", tags=["assistant"])


class AssistantQuery(BaseModel):
    """Request body for the assistant: the user's message (up to 2000 characters) and an optional
    conversation id to continue a conversation.
    """

    message: str = Field(min_length=1, max_length=2000)
    conversation_id: str | None = Field(default=None, max_length=100)


class AssistantResponse(BaseModel):
    """The assistant's reply: the text, the sources and tools it used, a trace id, the conversation
    id, and an action waiting for the user's confirmation, if any.
    """

    response: str
    sources: list[str]
    tool_calls: list[str]
    trace_id: str
    conversation_id: str
    pending_action: dict[str, Any] | None = None


def get_chat_model() -> BaseChatModel:
    """The language model for the assistant. Raises a 503 error when the assistant is not
    configured (provider not Anthropic, or no API key).
    """
    if settings.ASSISTANT_PROVIDER.strip().lower() != "anthropic" or not settings.ANTHROPIC_API_KEY:
        raise AppError(AI_UNAVAILABLE, AI_UNAVAILABLE_MESSAGE, 503)
    return build_llm()


def get_transport() -> httpx.AsyncBaseTransport | None:
    """The HTTP transport used for calls to the other services. It is the real network here, and
    tests replace it with a mock.
    """
    return None  # real network; tests override with an httpx.MockTransport


def get_retriever() -> Retriever:
    """The document retriever (RAG) used by the assistant."""

    async def _retrieve(
        query: str,
        source_prefix: str | None = None,
        require_citations: bool = False,
    ) -> Any:
        """Search the indexed documents for the query, optionally limited to a source prefix and to
        answers with citations.
        """
        return await retrieve(
            query, source_prefix=source_prefix, require_citations=require_citations
        )

    return _retrieve


@router.post("/query", response_model=AssistantResponse)
async def query(
    body: AssistantQuery,
    request: Request,
    user: User = Depends(get_current_user),
    llm: BaseChatModel = Depends(get_chat_model),
    transport: httpx.AsyncBaseTransport | None = Depends(get_transport),
    retriever: Retriever = Depends(get_retriever),
) -> AssistantResponse:
    """Answer one message of the signed-in user with the assistant, within a time limit. The user's
    token is passed on to the other services, so the assistant only sees what the user may see.
    Any failure becomes a 503 error.
    """
    ctx = AgentContext(
        # get_current_user already validated this header; it is forwarded so downstream
        # services authorize the same caller
        authorization=request.headers["authorization"],
        user_id=user.id,
        transport=transport,
        retriever=retriever,
    )
    try:
        async with asyncio.timeout(settings.ASSISTANT_TURN_TIMEOUT_SECONDS):
            result = await run_agent(
                body.message, ctx, llm=llm, conversation_id=body.conversation_id
            )
    except Exception as exc:
        logger.warning("Assistant turn failed (%s)", type(exc).__name__)
        raise AppError(AI_UNAVAILABLE, AI_UNAVAILABLE_MESSAGE, 503) from exc
    return AssistantResponse(
        response=result.response,
        sources=result.sources,
        tool_calls=result.tools_called,
        trace_id=result.trace_id,
        conversation_id=result.conversation_id,
        pending_action=result.pending_action,
    )
