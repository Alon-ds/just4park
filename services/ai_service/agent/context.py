import uuid
from dataclasses import dataclass
from typing import Protocol

import httpx

from services.ai_service.rag.retriever import RetrievalResult


class Retriever(Protocol):
    """The interface of the document search used by the assistant: a query, with an optional source
    prefix and a citations requirement, returns the matching chunks.
    """

    async def __call__(
        self,
        query: str,
        source_prefix: str | None = None,
        require_citations: bool = False,
    ) -> RetrievalResult:
        """Search the documents for the query."""
        ...


@dataclass
class AgentContext:
    """The identity and wiring of one assistant request: the user's token (authorization), the user id,
    and optional HTTP transport and document retriever.

    The tools always take the user's token from here and never from text written by the model. They
    send it to every other service, so each service checks the user's permissions itself.
    """

    authorization: str
    user_id: uuid.UUID
    transport: httpx.AsyncBaseTransport | None = None
    retriever: Retriever | None = None
