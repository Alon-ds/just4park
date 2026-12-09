"""Encrypted, time-limited storage for uploaded ticket files (FR-15: private file only)."""

import base64
import hashlib
from datetime import datetime, timedelta

from cryptography.fernet import Fernet
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from services.appeals_service.services import clock
from services.shared.config import settings
from services.shared.errors import VALIDATION, AppError
from services.shared.models import AppealDocument, AppealEvidenceDocument

RETENTION = timedelta(days=90)
MAX_BYTES = 10 * 1024 * 1024
ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp", "application/pdf"}

_MAGIC = {
    "image/jpeg": (b"\xff\xd8\xff",),
    "image/png": (b"\x89PNG\r\n\x1a\n",),
    "image/webp": (b"RIFF",),
    "application/pdf": (b"%PDF",),
}


def check_production_key() -> None:
    if settings.APPEALS_FILE_KEY:
        try:
            Fernet(settings.APPEALS_FILE_KEY.encode())
        except ValueError as exc:
            raise RuntimeError("APPEALS_FILE_KEY is not a valid Fernet key") from exc
    elif settings.ENV != "dev":
        raise RuntimeError("APPEALS_FILE_KEY must be set when ENV != 'dev'")


def _fernet() -> Fernet:
    if settings.APPEALS_FILE_KEY:
        return Fernet(settings.APPEALS_FILE_KEY.encode())
    check_production_key()
    # Dev only: derive a stable key from the (dev) JWT secret so local restarts can still decrypt.
    digest = hashlib.sha256(("appeals-dev:" + settings.JWT_SECRET).encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def validate_upload(content_type: str, data: bytes) -> None:
    if content_type not in ALLOWED_TYPES:
        raise AppError(VALIDATION, "Unsupported file type", 415, {"allowed": sorted(ALLOWED_TYPES)})
    if not data:
        raise AppError(VALIDATION, "Empty file", 422)
    if len(data) > MAX_BYTES:
        raise AppError(VALIDATION, "File too large", 413, {"max_bytes": MAX_BYTES})
    matches_content_type = data.startswith(_MAGIC[content_type])
    if content_type == "image/webp":
        # WebP uses a RIFF container with its own format identifier and declared size.
        matches_content_type = (
            matches_content_type
            and len(data) >= 20
            and data[8:12] == b"WEBP"
            and int.from_bytes(data[4:8], "little") == len(data) - 8
        )
    if not matches_content_type:
        raise AppError(VALIDATION, "File content does not match its type", 415)


def encrypt(data: bytes) -> bytes:
    return _fernet().encrypt(data)


def decrypt(token: bytes) -> bytes:
    return _fernet().decrypt(token)


def new_document(appeal_id: object, content_type: str, data: bytes) -> AppealDocument:
    now = clock.utcnow()
    return AppealDocument(
        appeal_id=appeal_id,
        content_type=content_type,
        size_bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        ciphertext=encrypt(data),
        uploaded_at=now,
        purge_after=now + RETENTION,
    )


def wipe(doc: AppealDocument, when: datetime | None = None) -> None:
    doc.ciphertext = None
    doc.deleted_at = when or clock.utcnow()


async def purge_expired(session: AsyncSession) -> int:
    """Delete file contents past their retention; returns how many files were wiped."""
    now = clock.utcnow()
    rows = await session.execute(
        select(AppealDocument).where(
            AppealDocument.purge_after <= now, AppealDocument.ciphertext.is_not(None)
        )
    )
    docs = list(rows.scalars())
    for doc in docs:
        wipe(doc, now)
    evidence_rows = await session.execute(
        select(AppealEvidenceDocument).where(
            AppealEvidenceDocument.purge_after <= now,
            AppealEvidenceDocument.ciphertext.is_not(None),
        )
    )
    evidence = list(evidence_rows.scalars())
    for document in evidence:
        document.ciphertext = None
        document.deleted_at = now
    await session.commit()
    return len(docs) + len(evidence)
