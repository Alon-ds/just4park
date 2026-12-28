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
    """Check the file encryption key at startup. A key that is set must be a valid Fernet key, and
    outside the dev environment a key is required. Raises RuntimeError otherwise.
    """
    if settings.APPEALS_FILE_KEY:
        try:
            Fernet(settings.APPEALS_FILE_KEY.encode())
        except ValueError as exc:
            raise RuntimeError("APPEALS_FILE_KEY is not a valid Fernet key") from exc
    elif settings.ENV != "dev":
        raise RuntimeError("APPEALS_FILE_KEY must be set when ENV != 'dev'")


def _fernet() -> Fernet:
    """The Fernet cipher for the uploaded files, from the configured key. In dev only, with no key,
    a stable key is derived from the dev JWT secret so local restarts can still decrypt.
    """
    if settings.APPEALS_FILE_KEY:
        return Fernet(settings.APPEALS_FILE_KEY.encode())
    check_production_key()
    # Dev only: derive a stable key from the (dev) JWT secret so local restarts can still decrypt.
    digest = hashlib.sha256(("appeals-dev:" + settings.JWT_SECRET).encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def validate_upload(content_type: str, data: bytes) -> None:
    """Check an uploaded ticket or evidence file: an allowed type (JPEG, PNG, WebP or PDF), not
    empty, within 10 MB, and starting with the file signature that matches its declared type.
    Raises a validation error otherwise.
    """
    if content_type not in ALLOWED_TYPES:
        raise AppError(VALIDATION, "Unsupported file type", 415, {"allowed": sorted(ALLOWED_TYPES)})
    if not data:
        raise AppError(VALIDATION, "Empty file", 422)
    if len(data) > MAX_BYTES:
        raise AppError(VALIDATION, "File too large", 413, {"max_bytes": MAX_BYTES})
    matches_content_type = data.startswith(_MAGIC[content_type])
    if content_type == "image/webp":
        matches_content_type = _is_webp(data)
    if not matches_content_type:
        raise AppError(VALIDATION, "File content does not match its type", 415)


def _is_webp(data: bytes) -> bool:
    """Check RIFF chunk bounds and require a minimally valid still/frame bitstream."""
    if (
        len(data) < 20
        or not data.startswith(b"RIFF")
        or data[8:12] != b"WEBP"
        or int.from_bytes(data[4:8], "little") != len(data) - 8
    ):
        return False

    def has_image_chunk(start: int, end: int, *, allow_frames: bool) -> tuple[bool, bool]:
        """Walk the chunks of a WebP file between two offsets and report whether it contains image
        data (and whether it is animated), stopping on a malformed chunk.
        """
        offset = start
        has_image = False
        while offset < end:
            if end - offset < 8:
                return False, False
            fourcc = data[offset : offset + 4]
            chunk_size = int.from_bytes(data[offset + 4 : offset + 8], "little")
            payload_start = offset + 8
            payload_end = payload_start + chunk_size
            padded_end = payload_end + (chunk_size & 1)
            if payload_end > end or padded_end > end:
                return False, False

            if fourcc == b"VP8 ":
                width = (
                    int.from_bytes(data[payload_start + 6 : payload_start + 8], "little") & 0x3FFF
                )
                height = (
                    int.from_bytes(data[payload_start + 8 : payload_start + 10], "little") & 0x3FFF
                )
                if (
                    chunk_size < 10
                    or data[payload_start + 3 : payload_start + 6] != b"\x9d\x01\x2a"
                    or width == 0
                    or height == 0
                ):
                    return False, False
                has_image = True
            elif fourcc == b"VP8L":
                if (
                    chunk_size < 5
                    or data[payload_start] != 0x2F
                    or int.from_bytes(data[payload_start + 1 : payload_start + 5], "little") >> 29
                ):
                    return False, False
                has_image = True
            elif fourcc == b"VP8X" and chunk_size != 10:
                return False, False
            elif fourcc == b"ANMF":
                if not allow_frames or chunk_size < 16:
                    return False, False
                valid, frame_has_image = has_image_chunk(
                    payload_start + 16, payload_end, allow_frames=False
                )
                if not valid or not frame_has_image:
                    return False, False
                has_image = True

            offset = padded_end
        return offset == end, has_image

    valid, has_image = has_image_chunk(12, len(data), allow_frames=True)
    return valid and has_image


def encrypt(data: bytes) -> bytes:
    """Encrypt file bytes."""
    return _fernet().encrypt(data)


def decrypt(token: bytes) -> bytes:
    """Decrypt file bytes."""
    return _fernet().decrypt(token)


def new_document(appeal_id: object, content_type: str, data: bytes) -> AppealDocument:
    """Create the stored record of an uploaded file: its type, size, SHA-256, the encrypted
    content, and the date after which it is purged (90 days).
    """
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
    """Erase a stored file's content and mark it deleted."""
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
