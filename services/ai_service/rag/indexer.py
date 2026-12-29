import asyncio
import re
import sys
import uuid
from pathlib import Path

from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from services.ai_service.rag.embedder import Embedder, get_embedder
from services.shared.database import SessionLocal
from services.shared.models import RagChunk

# The plan specifies 500-token chunks with 100-token overlap. Tokenizers are model-specific,
# so this uses characters as the approximation (Hebrew words are short, so 500 chars is
# roughly 100-150 tokens: small enough to keep each chunk about a single lot or rule).
CHUNK_SIZE = 500
CHUNK_OVERLAP = 100
SUFFIXES = {".md", ".txt"}
_NAMESPACE = uuid.UUID("6f1c2d34-5a6b-4c7d-8e9f-0a1b2c3d4e5f")
_URL = re.compile(r"https://[^\s)>]+")


def chunk_text(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """Cut a text into pieces (chunks) of about 500 characters, with 100 characters shared between
    neighbours.

    It splits on blank lines first and then joins paragraphs up to the size. A paragraph that is too
    long is cut at spaces. The shared part keeps a sentence from being lost at a cut. Raises
    ValueError for a size that is not positive or an overlap outside 0 to size.
    """
    if size <= 0:
        raise ValueError(f"size must be positive, got {size}")
    if not 0 <= overlap < size:
        raise ValueError(f"overlap must be in [0, size), got overlap={overlap}, size={size}")
    text = text.strip()
    if not text:
        return []
    paragraphs = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]
    if not paragraphs:
        return []
    chunks: list[str] = []
    current = ""
    for para in paragraphs:
        sep_len = 2 if current else 0  # "\n\n" separator
        if current and len(current) + sep_len + len(para) > size:
            chunks.append(current)
            if overlap and len(current) > overlap:
                current = current[-overlap:].lstrip()
            else:
                current = ""
        if len(para) > size:
            if current:
                chunks.append(current)
                current = ""
            chunks.extend(_sliding_window(para, size, overlap))
            continue
        # After carrying overlap, verify the combined length still fits.
        sep_len = 2 if current else 0
        if current and len(current) + sep_len + len(para) > size:
            chunks.append(current)
            current = para
        else:
            current = f"{current}\n\n{para}" if current else para
    if current:
        chunks.append(current)
    return chunks


def _sliding_window(text: str, size: int, overlap: int) -> list[str]:
    """Cut a long text into overlapping pieces, preferring to cut at spaces.

    It always moves forward and never loses text: a stretch with no spaces (a long link, for
    example) is cut at any character instead of being skipped.
    """
    chunks: list[str] = []
    start = 0
    n = len(text)
    while start < n:
        end = min(start + size, n)
        if end < n:
            cut = max(text.rfind("\n", start, end), text.rfind(" ", start, end))
            if cut > start + overlap:
                end = cut
        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= n:
            break
        next_start = max(end - overlap, start + 1)
        # Prefer a whitespace-aligned resume, but only if one exists before `end`
        # (aligning past `end` would skip past the chunk boundary and drop content).
        aligned = next_start
        while aligned < end and not text[aligned - 1].isspace():
            aligned += 1
        start = aligned if aligned < end else next_start
    return chunks


def chunk_id(source: str, index: int) -> uuid.UUID:
    """A stable id for a chunk, from its source file and index, so re-indexing replaces the same
    chunk.
    """
    return uuid.uuid5(_NAMESPACE, f"{source}#{index}")


async def _index(session: AsyncSession, docs_dir: str, embedder: Embedder) -> int:
    """Read the supported documents of a folder, split them into chunks, embed them and store the
    chunks. Raises an error when the folder has no supported documents.
    """
    root = Path(docs_dir)
    paths = sorted(p for p in root.rglob("*") if p.suffix in SUFFIXES and p.is_file())
    if not paths:
        raise ValueError(f"RAG documents directory contains no supported documents: {root}")
    total = 0
    for path in paths:
        source = path.relative_to(root).as_posix()
        document = path.read_text(encoding="utf-8")
        chunks = chunk_text(document)
        vectors = await embedder.embed(chunks) if chunks else []
        for i, (content, vector) in enumerate(zip(chunks, vectors, strict=True)):
            citations = list(dict.fromkeys(_URL.findall(content)))
            values = {
                "id": chunk_id(source, i),
                "content": content,
                "embedding": vector,
                "source": source,
                "meta": {
                    "chunk_index": i,
                    "sample_content": True,
                    "citations": citations,
                },
            }
            stmt = insert(RagChunk).values(**values)
            await session.execute(
                stmt.on_conflict_do_update(
                    index_elements=[RagChunk.id],
                    set_={k: stmt.excluded[k] for k in ("content", "embedding", "metadata")},
                )
            )
        # Drop chunks left over from a previous, longer version of the same document.
        stale = delete(RagChunk).where(
            RagChunk.source == source,
            RagChunk.id.notin_([chunk_id(source, i) for i in range(len(chunks))]),
        )
        await session.execute(stale)
        total += len(chunks)
    if total == 0:
        raise ValueError(f"RAG documents directory contains no content: {root}")
    await session.commit()
    return total


async def index_documents(
    docs_dir: str, session: AsyncSession | None = None, embedder: Embedder | None = None
) -> int:
    """Read every .md and .txt file under a folder, cut it into chunks, embed them and save them.
    Returns the number of chunks.

    Safe to run again: a chunk id comes from its file and position, so the same chunk is replaced,
    not duplicated.
    """
    root = Path(docs_dir)
    if not root.is_dir():
        raise FileNotFoundError(f"RAG documents directory does not exist: {root}")
    emb = embedder or get_embedder()
    if session is not None:
        return await _index(session, docs_dir, emb)
    async with SessionLocal() as own:
        return await _index(own, docs_dir, emb)


async def _main(docs_dir: str) -> None:
    """Command-line entry: index the folder and print the number of chunks."""
    count = await index_documents(docs_dir)
    print(f"indexed {count} chunks from {docs_dir}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python -m services.ai_service.rag.indexer <docs_dir>")
    asyncio.run(_main(sys.argv[1]))
