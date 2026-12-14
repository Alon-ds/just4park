import base64

import pytest

from services.appeals_service.services.storage import validate_upload
from services.shared.errors import AppError

VALID_WEBP = base64.b64decode("UklGRhoAAABXRUJQVlA4TA4AAAAvAAAAAAcQEf0PRET/Aw==")


def _chunk(fourcc: bytes, payload: bytes) -> bytes:
    chunk = fourcc + len(payload).to_bytes(4, "little") + payload
    return chunk + (b"\x00" if len(payload) % 2 else b"")


def _container(*chunks: bytes) -> bytes:
    body = b"WEBP" + b"".join(chunks)
    return b"RIFF" + len(body).to_bytes(4, "little") + body


def _lossy_image_chunk() -> bytes:
    payload = b"\x10\x00\x00\x9d\x01\x2a\x01\x00\x01\x00"
    return _chunk(b"VP8 ", payload)


def test_webp_accepts_a_valid_image_chunk() -> None:
    validate_upload("image/webp", VALID_WEBP)


def test_webp_accepts_a_lossy_image_chunk() -> None:
    validate_upload("image/webp", _container(_lossy_image_chunk()))


def test_webp_accepts_image_data_inside_an_animation_frame() -> None:
    extended_header = _chunk(b"VP8X", b"\x02" + b"\x00" * 9)
    animation = _chunk(b"ANIM", b"\x00" * 6)
    frame = _chunk(b"ANMF", b"\x00" * 16 + _lossy_image_chunk())

    validate_upload("image/webp", _container(extended_header, animation, frame))


def test_webp_rejects_a_riff_container_without_image_data() -> None:
    payload = b"RIFF" + (12).to_bytes(4, "little") + b"WEBP" + b"JUNK" + (0).to_bytes(4, "little")

    with pytest.raises(AppError):
        validate_upload("image/webp", payload)


@pytest.mark.parametrize(
    "chunk",
    [
        b"VP8 " + (32).to_bytes(4, "little") + b"short",
        b"VP8L" + (1).to_bytes(4, "little") + b"x",
        b"VP8 " + (10).to_bytes(4, "little") + b"\x10\x00\x00\x9d\x01\x2a\x00\x00\x01\x00",
        b"VP8L" + (5).to_bytes(4, "little") + b"\x2f\x00\x00\x00\xe0",
    ],
)
def test_webp_rejects_truncated_or_malformed_image_chunks(chunk: bytes) -> None:
    chunk_size = int.from_bytes(chunk[4:8], "little")
    padded_chunk = chunk + (b"\x00" if chunk_size % 2 else b"")
    payload = _container(padded_chunk)

    with pytest.raises(AppError):
        validate_upload("image/webp", payload)
