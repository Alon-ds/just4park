"""Private encrypted storage for files supporting a parking appeal."""

import hashlib
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from services.appeals_service.services import clock, storage
from services.shared.models import AppealEvidenceDocument


async def add(
    session: AsyncSession,
    appeal_id: uuid.UUID,
    content_type: str,
    data: bytes,
) -> AppealEvidenceDocument:
    """Validate and store an evidence file of an appeal (encrypted, with its checksum and purge
    date).
    """
    storage.validate_upload(content_type, data)
    now = clock.utcnow()
    document = AppealEvidenceDocument(
        appeal_id=appeal_id,
        content_type=content_type,
        size_bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        ciphertext=storage.encrypt(data),
        uploaded_at=now,
        purge_after=now + storage.RETENTION,
    )
    session.add(document)
    await session.commit()
    await session.refresh(document)
    return document


async def list_for_appeal(
    session: AsyncSession, appeal_id: uuid.UUID
) -> list[AppealEvidenceDocument]:
    """The evidence files of an appeal, newest first."""
    result = await session.execute(
        select(AppealEvidenceDocument)
        .where(AppealEvidenceDocument.appeal_id == appeal_id)
        .order_by(AppealEvidenceDocument.uploaded_at.desc())
    )
    return list(result.scalars())


async def get(
    session: AsyncSession, appeal_id: uuid.UUID, document_id: uuid.UUID
) -> AppealEvidenceDocument | None:
    """One evidence file of an appeal by id, or None."""
    result = await session.execute(
        select(AppealEvidenceDocument).where(
            AppealEvidenceDocument.appeal_id == appeal_id,
            AppealEvidenceDocument.id == document_id,
        )
    )
    return result.scalar_one_or_none()


async def delete(session: AsyncSession, document: AppealEvidenceDocument) -> None:
    """Erase an evidence file's content and mark it deleted."""
    document.ciphertext = None
    document.deleted_at = clock.utcnow()
    await session.commit()
