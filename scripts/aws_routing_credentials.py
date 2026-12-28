"""Safe credential-file maintenance for the local, read-only routing mount."""

from __future__ import annotations

import json
import os
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any


class CredentialDocumentError(ValueError):
    """An AWS CLI process document is incomplete, malformed, or too short-lived."""


REQUIRED_CREDENTIAL_FIELDS = ("AccessKeyId", "SecretAccessKey", "SessionToken")


def credential_expiration(document: dict[str, Any]) -> datetime:
    """The expiration time of a credentials document, as UTC. It must exist and include a time
    zone; otherwise CredentialDocumentError.
    """
    value = document.get("Expiration")
    if not isinstance(value, str):
        raise CredentialDocumentError("Expiration is missing")
    try:
        expiration = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise CredentialDocumentError("Expiration is invalid") from exc
    if expiration.tzinfo is None:
        raise CredentialDocumentError("Expiration must include a timezone")
    return expiration.astimezone(UTC)


def parse_credential_document(
    document: dict[str, Any],
    *,
    now: datetime | None = None,
    minimum_lifetime: timedelta = timedelta(minutes=2),
) -> dict[str, Any]:
    """Validate process-format credentials without including values in errors."""
    current = (now or datetime.now(UTC)).astimezone(UTC)
    if document.get("Version") != 1:
        raise CredentialDocumentError("Credential process version is unsupported")
    for field in REQUIRED_CREDENTIAL_FIELDS:
        if not isinstance(document.get(field), str) or not document[field].strip():
            raise CredentialDocumentError(f"{field} is missing")
    expiration = credential_expiration(document)
    if expiration <= current + minimum_lifetime:
        raise CredentialDocumentError("Credentials are expired or too close to expiry")
    return {
        "Version": 1,
        "AccessKeyId": document["AccessKeyId"],
        "SecretAccessKey": document["SecretAccessKey"],
        "SessionToken": document["SessionToken"],
        "Expiration": expiration.isoformat().replace("+00:00", "Z"),
    }


def should_refresh(
    current_document: dict[str, Any] | None,
    *,
    now: datetime | None = None,
    refresh_before: timedelta = timedelta(minutes=10),
) -> bool:
    """True when the credentials are missing, invalid, or expire within the next 10 minutes (or the
    given margin).
    """
    current = (now or datetime.now(UTC)).astimezone(UTC)
    if current_document is None:
        return True
    try:
        expiration = credential_expiration(current_document)
    except CredentialDocumentError:
        return True
    return expiration <= current + refresh_before


def _read_document(path: Path) -> dict[str, Any] | None:
    """Read a credentials file as a dict; None when it is missing or invalid."""
    try:
        value = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return None
    return value if isinstance(value, dict) else None


def atomic_replace_credentials(
    target: Path,
    document: dict[str, Any],
    *,
    now: datetime | None = None,
) -> bool:
    """Atomically install validated credentials, retaining a longer valid lease."""
    current = (now or datetime.now(UTC)).astimezone(UTC)
    credentials = parse_credential_document(document, now=current)
    if target.is_symlink():
        raise CredentialDocumentError("Credential target must not be a symlink")

    old = _read_document(target)
    if old is not None:
        try:
            old_expiration = credential_expiration(old)
        except CredentialDocumentError:
            old_expiration = None
        new_expiration = credential_expiration(credentials)
        if old_expiration is not None and old_expiration > max(current, new_expiration):
            os.chmod(target, 0o600)
            return False

    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(target.parent, 0o700)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{target.name}.", suffix=".tmp", dir=target.parent
    )
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(credentials, stream, separators=(",", ":"))
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_name, target)
        directory_fd = os.open(target.parent, os.O_RDONLY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
        return True
    finally:
        try:
            os.unlink(temporary_name)
        except FileNotFoundError:
            pass
