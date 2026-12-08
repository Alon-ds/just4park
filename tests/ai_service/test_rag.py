from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from services.ai_service.rag.embedder import EMBEDDING_DIM, HashingEmbedder, get_embedder
from services.ai_service.rag.indexer import chunk_text, index_documents
from services.ai_service.rag.retriever import retrieve
from services.shared.config import settings
from services.shared.models import RagChunk

CORPUS = Path(__file__).resolve().parents[2] / "docs" / "rag"


async def test_indexing_missing_corpus_fails_loudly(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="RAG documents directory"):
        await index_documents(str(tmp_path / "missing"), embedder=HashingEmbedder())


async def test_indexing_empty_corpus_fails_loudly(db_session: AsyncSession, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="contains no supported documents"):
        await index_documents(str(tmp_path), session=db_session, embedder=HashingEmbedder())


async def test_indexing_empty_document_fails_loudly(
    db_session: AsyncSession, tmp_path: Path
) -> None:
    (tmp_path / "empty.md").write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="contains no content"):
        await index_documents(str(tmp_path), session=db_session, embedder=HashingEmbedder())


async def test_hashing_embedder_is_deterministic_normalized_and_1024d() -> None:
    e = HashingEmbedder()
    a, b = await e.embed(
        [
            "\u05d7\u05e0\u05d9\u05d5\u05df \u05d3\u05d9\u05d6\u05e0\u05d2\u05d5\u05e3",
            "\u05d7\u05e0\u05d9\u05d5\u05df \u05d3\u05d9\u05d6\u05e0\u05d2\u05d5\u05e3",
        ]
    )
    assert a == b and len(a) == EMBEDDING_DIM == 1024
    assert abs(sum(x * x for x in a) - 1.0) < 1e-6


async def test_hashing_embedder_similar_text_scores_higher() -> None:
    e = HashingEmbedder()
    q, close, far = await e.embed(
        [
            "\u05e9\u05e2\u05d5\u05ea \u05e4\u05e2\u05d9\u05dc\u05d5\u05ea \u05d3\u05d9\u05d6\u05e0\u05d2\u05d5\u05e3",
            "\u05d7\u05e0\u05d9\u05d5\u05df \u05d3\u05d9\u05d6\u05e0\u05d2\u05d5\u05e3 \u05e4\u05ea\u05d5\u05d7",
            "xyz qwerty",
        ]
    )
    dot = lambda u, v: sum(x * y for x, y in zip(u, v, strict=True))  # noqa: E731
    assert dot(q, close) > dot(q, far)


def test_get_embedder_picks_voyage_only_with_key(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(settings, "VOYAGE_API_KEY", "")
    assert isinstance(get_embedder(), HashingEmbedder)
    monkeypatch.setattr(settings, "VOYAGE_API_KEY", "k")
    assert type(get_embedder()).__name__ == "VoyageEmbedder"


def test_chunking_respects_size_and_overlap() -> None:
    text = " ".join(f"\u05de\u05d9\u05dc\u05d4{i}" for i in range(400))
    chunks = chunk_text(text, size=500, overlap=100)
    assert len(chunks) > 1
    assert all(len(c) <= 500 for c in chunks)
    for i in range(len(chunks) - 1):
        tail = chunks[i][-80:]
        assert tail in chunks[i + 1], "consecutive chunks must share overlapping content"
    assert chunk_text("\u05e7\u05e6\u05e8", size=500, overlap=100) == ["\u05e7\u05e6\u05e8"]
    assert chunk_text("   ", size=500, overlap=100) == []


def test_chunking_preserves_paragraphs() -> None:
    para_a = "\u05e4\u05e1\u05e7\u05d4 \u05e8\u05d0\u05e9\u05d5\u05e0\u05d4 " * 10  # ~110 chars
    para_b = "\u05e4\u05e1\u05e7\u05d4 \u05e9\u05e0\u05d9\u05d9\u05d4 " * 10
    para_c = "\u05e4\u05e1\u05e7\u05d4 \u05e9\u05dc\u05d9\u05e9\u05d9\u05ea " * 10
    text = f"{para_a}\n\n{para_b}\n\n{para_c}"
    chunks = chunk_text(text, size=250, overlap=50)
    assert len(chunks) >= 2
    assert all(len(c) <= 250 for c in chunks)


def test_chunking_long_paragraph_overlap_across_boundary() -> None:
    """When a single paragraph exceeds size, sliding-window overlap is preserved."""
    long_para = " ".join(f"\u05de\u05d9\u05dc\u05d4{i}" for i in range(300))
    chunks = chunk_text(long_para, size=400, overlap=80)
    assert len(chunks) > 1
    for i in range(len(chunks) - 1):
        tail = chunks[i][-60:]
        assert tail in chunks[i + 1], "long-paragraph sliding window must overlap"


def test_chunking_overlap_does_not_exceed_size() -> None:
    """Overlap suffix + next paragraph must not produce a chunk larger than size."""
    para_a = "A" * 90
    para_b = "B" * 90
    chunks = chunk_text(f"{para_a}\n\n{para_b}", size=100, overlap=20)
    sizes = [len(c) for c in chunks]
    assert all(s <= 100 for s in sizes), f"chunk exceeded size limit: {sizes}"
    assert len(chunks) >= 2


def test_chunking_preserves_long_unbroken_token() -> None:
    """A 240-char whitespace-free token must not be truncated: all source chars must appear
    in some chunk. Regresses the sliding-window bug where the whitespace-align loop advanced
    past the chunk boundary and dropped the tail."""
    text = ("A" * 120) + ("B" * 120)
    chunks = chunk_text(text, size=100, overlap=20)
    joined = "".join(chunks)
    # Overlap means chars may appear in more than one chunk; the floor is the source count.
    assert joined.count("A") >= 120, f"lost A chars: {joined.count('A')}/120"
    assert joined.count("B") >= 120, f"lost B chars: {joined.count('B')}/120"
    assert all(len(c) <= 100 for c in chunks), f"size violated: {[len(c) for c in chunks]}"
    assert len(chunks) >= 2
    # Final chunk must carry the tail of the input.
    assert chunks[-1].endswith("B" * min(80, len(chunks[-1])))


def test_chunking_forward_progress_on_pathological_input() -> None:
    """No infinite loop and no silent drop on a long whitespace-free input."""
    text = "z" * 1000
    chunks = chunk_text(text, size=100, overlap=25)
    # Every source char appears in at least one chunk.
    assert "".join(chunks).count("z") >= 1000
    assert all(len(c) <= 100 for c in chunks)
    # Forward progress: chunk count is bounded above by ceil(n / (size - overlap)) + slack.
    assert len(chunks) <= (1000 // (100 - 25)) + 2


def test_chunking_invalid_params() -> None:
    import pytest

    with pytest.raises(ValueError, match="size must be positive"):
        chunk_text("hello", size=0)
    with pytest.raises(ValueError, match="overlap must be in"):
        chunk_text("hello", size=100, overlap=100)
    with pytest.raises(ValueError, match="overlap must be in"):
        chunk_text("hello", size=100, overlap=-1)


async def test_rag_returns_source_for_tariff_question(db_session: AsyncSession) -> None:
    await index_documents(str(CORPUS), session=db_session)
    result = await retrieve("What data is available for a public parking lot?", session=db_session)
    assert len(result.chunks) > 0
    assert any("availability" in chunk.text.lower() for chunk in result.chunks)
    assert all(chunk.source.endswith(".md") for chunk in result.chunks)
    assert result.chunks[0].score >= result.chunks[-1].score


async def test_legal_retrieval_filters_in_database_and_returns_official_urls(
    db_session: AsyncSession,
) -> None:
    await index_documents(str(CORPUS), session=db_session)
    result = await retrieve(
        "shared condominium parking rental",
        session=db_session,
        min_score=-1,
        source_prefix="legal/",
        require_citations=True,
    )
    assert result.chunks
    assert all(chunk.source.startswith("legal/") for chunk in result.chunks)
    assert all(chunk.citations for chunk in result.chunks)
    assert all(url.startswith("https://") for chunk in result.chunks for url in chunk.citations)


async def test_rag_no_result_returns_unknown(db_session: AsyncSession) -> None:
    await index_documents(str(CORPUS), session=db_session)
    result = await retrieve(
        "\u05de\u05d4 \u05de\u05d7\u05d9\u05e8 \u05d7\u05e0\u05d9\u05d5\u05df \u05e9\u05dc\u05d0 \u05e7\u05d9\u05d9\u05dd \u05d1\u05db\u05dc\u05dc?",
        session=db_session,
    )
    assert result.chunks == []


async def test_reindexing_does_not_duplicate(db_session: AsyncSession) -> None:
    first = await index_documents(str(CORPUS), session=db_session)
    second = await index_documents(str(CORPUS), session=db_session)
    count = await db_session.scalar(select(func.count()).select_from(RagChunk))
    assert count is not None
    assert first == second == count > 0


async def test_reindexing_removes_chunks_that_no_longer_exist(
    db_session: AsyncSession, tmp_path: Path
) -> None:
    doc = tmp_path / "a.md"
    doc.write_text(
        "\n\n".join(
            f"\u05e4\u05e1\u05e7\u05d4 {i} " + "\u05de\u05d9\u05dc\u05d4 " * 80 for i in range(6)
        ),
        encoding="utf-8",
    )
    await index_documents(str(tmp_path), session=db_session)
    before = await db_session.scalar(select(func.count()).select_from(RagChunk))
    doc.write_text("\u05e7\u05e6\u05e8", encoding="utf-8")
    await index_documents(str(tmp_path), session=db_session)
    after = await db_session.scalar(select(func.count()).select_from(RagChunk))
    assert before and before > 1 and after == 1
