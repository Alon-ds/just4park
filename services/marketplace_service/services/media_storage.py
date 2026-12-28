"""Local development media storage; callers only pass server-generated keys."""

from __future__ import annotations

import os
import re
import uuid
import warnings
from io import BytesIO
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from services.shared.errors import AppError

MAX_IMAGE_BYTES = 10 * 1024 * 1024
ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}
MEDIA_ROOT = Path(os.environ.get("JUST4PARK_MEDIA_DIR", "data/listing-media")).resolve()
_KEY_PATTERN = re.compile(r"^[0-9a-f]{32}\.(jpg|png|webp)$")
_SIGNATURES = {
    "image/jpeg": (b"\xff\xd8\xff", "jpg", "JPEG"),
    "image/png": (b"\x89PNG\r\n\x1a\n", "png", "PNG"),
    "image/webp": (b"RIFF", "webp", "WEBP"),
}


def validate_image(content_type: str, data: bytes) -> str:
    """Check an uploaded image: an allowed type, not empty, within the size limit (10 MiB), and the
    file's own signature matches its declared type. Returns the file extension.
    """
    if content_type not in ALLOWED_IMAGE_TYPES:
        raise AppError("VALIDATION", "Unsupported image type", 415)
    if not data:
        raise AppError("VALIDATION", "Empty image", 422)
    if len(data) > MAX_IMAGE_BYTES:
        raise AppError("VALIDATION", "Image exceeds the 10 MiB limit", 413)
    signature, extension, expected_format = _SIGNATURES[content_type]
    valid = data.startswith(signature)
    if content_type == "image/webp":
        valid = valid and len(data) >= 12 and data[8:12] == b"WEBP"
    if not valid:
        raise AppError("VALIDATION", "Image content does not match its media type", 415)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            image = Image.open(BytesIO(data))
            if image.format != expected_format or image.width * image.height > 60_000_000:
                raise ValueError("unsupported image format or dimensions")
            image.verify()
    except (
        OSError,
        ValueError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
        UnidentifiedImageError,
    ) as exc:
        raise AppError("VALIDATION", "Image is malformed or too large to decode", 415) from exc
    return extension


def new_storage_key(extension: str) -> str:
    """A new random file name for a stored image."""
    return f"{uuid.uuid4().hex}.{extension}"


def _path(storage_key: str) -> Path:
    """The path of a stored file, only for a valid key (so a key cannot point outside the media
    folder).
    """
    if not _KEY_PATTERN.fullmatch(storage_key):
        raise ValueError("invalid media storage key")
    return MEDIA_ROOT / storage_key


def write(storage_key: str, data: bytes) -> None:
    """Write the file safely: to a temporary file first, then replace the target."""
    target = _path(storage_key)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(target.suffix + ".tmp")
    temporary.write_bytes(data)
    temporary.replace(target)


def read(storage_key: str) -> bytes:
    """Read a stored file."""
    return _path(storage_key).read_bytes()


def remove(storage_key: str) -> None:
    """Delete a stored file if it exists."""
    _path(storage_key).unlink(missing_ok=True)
