import logging
from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from services.ai_service.rag.embedder import Embedder, get_embedder
from services.shared.database import SessionLocal
from services.shared.models import RagChunk

logger = logging.getLogger(__name__)


@dataclass
class RagChunkOut:
    """A chunk found by the search: its text, source, similarity score and citations."""

    text: str
    source: str
    score: float  # cosine similarity, 1 - pgvector cosine distance
    citations: list[str] = field(default_factory=list)


@dataclass
class RetrievalResult:
    """The result of a document search: the list of chunks found."""

    chunks: list[RagChunkOut] = field(default_factory=list)


async def _search(
    session: AsyncSession,
    query: str,
    top_k: int,
    min_score: float | None,
    embedder: Embedder,
    source_prefix: str | None,
    require_citations: bool,
) -> RetrievalResult:
    """Embed the query and find the closest chunks in the database (cosine similarity), above a
    minimum score, optionally only from a source prefix or with citations. An empty index gives
    an empty result.
    """
    # Graceful handling: if index is empty, return empty result instead of crashing
    count = await session.scalar(select(func.count()).select_from(RagChunk))
    if not count:
        logger.warning("RAG index is empty; returning no results")
        return RetrievalResult()
    (vector,) = await embedder.embed([query])
    floor = embedder.default_min_score if min_score is None else min_score
    distance = RagChunk.embedding.cosine_distance(vector)
    stmt = select(RagChunk.content, RagChunk.source, RagChunk.meta, distance.label("distance"))
    if source_prefix is not None:
        stmt = stmt.where(RagChunk.source.startswith(source_prefix))
    if require_citations:
        stmt = stmt.where(func.jsonb_array_length(RagChunk.meta["citations"]) > 0)
    rows = await session.execute(stmt.order_by(distance).limit(top_k))
    chunks = [
        RagChunkOut(
            text=str(content),
            source=str(source),
            score=1.0 - float(str(distance_value)),  # type: ignore[arg-type]
            citations=[
                str(url) for url in (meta if isinstance(meta, dict) else {}).get("citations", [])
            ],
        )
        for content, source, meta, distance_value in rows.all()
    ]
    return RetrievalResult(chunks=[c for c in chunks if c.score >= floor])


async def retrieve(
    query: str,
    session: AsyncSession | None = None,
    top_k: int = 5,
    min_score: float | None = None,
    embedder: Embedder | None = None,
    source_prefix: str | None = None,
    require_citations: bool = False,
) -> RetrievalResult:
    """Find the document chunks that best match a question (the top 5 by default, by cosine
    similarity).

    Chunks below the minimum score are dropped. So if the documents have no answer, the result is
    empty, and the assistant must say it does not know. You can limit the search to a source prefix
    or to chunks that have citations.
    """
    emb = embedder or get_embedder()
    if session is not None:
        return await _search(
            session, query, top_k, min_score, emb, source_prefix, require_citations
        )
    async with SessionLocal() as own:
        return await _search(own, query, top_k, min_score, emb, source_prefix, require_citations)
