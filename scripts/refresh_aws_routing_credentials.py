#!/usr/bin/env python3
"""Refresh the host-owned credential_process file without exposing credentials."""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

try:
    from .aws_routing_credentials import (
        CredentialDocumentError,
        atomic_replace_credentials,
        credential_expiration,
        parse_credential_document,
        should_refresh,
    )
except ImportError:  # Executed by launchd as a standalone script.
    from aws_routing_credentials import (  # type: ignore[no-redef]
        CredentialDocumentError,
        atomic_replace_credentials,
        credential_expiration,
        parse_credential_document,
        should_refresh,
    )


Runner = Callable[..., subprocess.CompletedProcess[str]]
REFRESH_BEFORE = timedelta(minutes=10)
MINIMUM_LIFETIME = timedelta(minutes=2)


def _run_json(
    command: list[str],
    *,
    runner: Runner,
    env: dict[str, str],
) -> dict[str, Any]:
    """Run an AWS CLI command and return its JSON output. A CLI that cannot start, or a non-zero
    exit, raises CredentialDocumentError.
    """
    try:
        result = runner(command, capture_output=True, text=True, env=env, check=False)
    except OSError as exc:
        raise CredentialDocumentError("AWS CLI could not be started") from exc
    if result.returncode != 0:
        raise CredentialDocumentError("AWS CLI command failed")
    try:
        parsed = json.loads(result.stdout)
    except (json.JSONDecodeError, TypeError) as exc:
        raise CredentialDocumentError("AWS CLI returned invalid JSON") from exc
    if not isinstance(parsed, dict):
        raise CredentialDocumentError("AWS CLI returned an invalid document")
    return parsed


def refresh_credentials(
    target: Path,
    *,
    profile: str = "default",
    aws_executable: str = "aws",
    runner: Runner = subprocess.run,
    now: datetime | None = None,
    force: bool = False,
) -> str:
    """Refresh only near expiry and validate exported credentials via STS."""
    current = (now or datetime.now(UTC)).astimezone(UTC)
    if target.is_symlink():
        raise CredentialDocumentError("Credential target must not be a symlink")
    old: dict[str, Any] | None = None
    try:
        value = json.loads(target.read_text())
        old = value if isinstance(value, dict) else None
    except (OSError, json.JSONDecodeError):
        pass
    if not force and not should_refresh(old, now=current, refresh_before=REFRESH_BEFORE):
        return "current"

    executable = shutil.which(aws_executable) or aws_executable
    host_env = os.environ.copy()
    host_env.update(
        {"AWS_PROFILE": profile, "AWS_DEFAULT_PROFILE": profile, "AWS_DEFAULT_REGION": "us-east-1"}
    )
    host_identity = _run_json(
        [executable, "sts", "get-caller-identity", "--region", "us-east-1", "--output", "json"],
        runner=runner,
        env=host_env,
    )
    exported = _run_json(
        [
            executable,
            "configure",
            "export-credentials",
            "--profile",
            profile,
            "--format",
            "process",
        ],
        runner=runner,
        env=host_env,
    )
    credentials = parse_credential_document(
        exported,
        now=current,
        minimum_lifetime=MINIMUM_LIFETIME,
    )

    validation_env = host_env.copy()
    for name in (
        "AWS_PROFILE",
        "AWS_DEFAULT_PROFILE",
        "AWS_CONFIG_FILE",
        "AWS_SHARED_CREDENTIALS_FILE",
    ):
        validation_env.pop(name, None)
    validation_env.update(
        {
            "AWS_ACCESS_KEY_ID": credentials["AccessKeyId"],
            "AWS_SECRET_ACCESS_KEY": credentials["SecretAccessKey"],
            "AWS_SESSION_TOKEN": credentials["SessionToken"],
            "AWS_DEFAULT_REGION": "us-east-1",
            "AWS_REGION": "us-east-1",
            "AWS_EC2_METADATA_DISABLED": "true",
        }
    )
    exported_identity = _run_json(
        [executable, "sts", "get-caller-identity", "--region", "us-east-1", "--output", "json"],
        runner=runner,
        env=validation_env,
    )
    if host_identity.get("Account") != exported_identity.get("Account") or host_identity.get(
        "Arn"
    ) != exported_identity.get("Arn"):
        raise CredentialDocumentError("Exported credential identity differs from host profile")

    changed = atomic_replace_credentials(target, credentials, now=current)
    return "refreshed" if changed else "retained_valid"


def _read_state(path: Path) -> dict[str, Any]:
    """Read the saved retry state (attempts and the time to retry); an empty dict when the file is
    missing or invalid.
    """
    try:
        value = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


def _write_state(path: Path, value: dict[str, Any]) -> None:
    """Write the retry state to a private file (owner-only permissions) in a safe way: to a
    temporary file first, flushed to disk, then moved into place.
    """
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(value, stream, separators=(",", ":"))
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_name, path)
    finally:
        try:
            os.unlink(temporary_name)
        except FileNotFoundError:
            pass


def _next_retry(attempts: int, now: datetime) -> datetime:
    """The time of the next retry after a failed refresh: 5 minutes after the first failure,
    doubling up to 1 hour.
    """
    delay = min(300 * (2 ** min(max(attempts - 1, 0), 4)), 3600)
    return now + timedelta(seconds=delay)


def main(argv: list[str] | None = None) -> int:
    """Refresh the routing credentials file for the services. It takes a lock so two runs do not
    overlap, skips while a failure back-off is in force (unless forced), refreshes the
    credentials and prints the new expiration, and on a failure saves the retry state and
    returns 1.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--directory",
        type=Path,
        default=Path.home() / ".aws" / "just4park-routing",
    )
    parser.add_argument("--profile", default="default")
    parser.add_argument("--force", action="store_true", help="ignore the saved retry backoff once")
    args = parser.parse_args(argv)

    os.umask(0o077)
    args.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(args.directory, 0o700)
    lock_path = args.directory / ".refresh.lock"
    lock_fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("credentials_refresh_skipped=locked")
            return 0

        now = datetime.now(UTC)
        state_path = args.directory / ".refresh-state.json"
        state = _read_state(state_path)
        try:
            retry_after = datetime.fromisoformat(
                state.get("retry_after", "").replace("Z", "+00:00")
            )
        except (AttributeError, ValueError):
            retry_after = None
        if (
            not args.force
            and retry_after
            and retry_after.tzinfo
            and now < retry_after.astimezone(UTC)
        ):
            print("credentials_refresh_skipped=backoff")
            return 0

        target = args.directory / "routing-process.json"
        try:
            result = refresh_credentials(target, profile=args.profile, force=args.force)
        except (CredentialDocumentError, OSError) as exc:
            attempts = int(state.get("attempts", 0)) + 1
            retry = _next_retry(attempts, now)
            _write_state(
                state_path,
                {"attempts": attempts, "retry_after": retry.isoformat().replace("+00:00", "Z")},
            )
            print(
                f"credentials_refresh_failed={type(exc).__name__}; retry_after={retry.isoformat()}"
            )
            return 1
        _write_state(state_path, {"attempts": 0, "retry_after": None})
        expiration = credential_expiration_from_file(target)
        print(f"credentials_refresh={result}; expiration={expiration.isoformat()}")
        return 0
    finally:
        os.close(lock_fd)


def credential_expiration_from_file(path: Path) -> datetime:
    """The expiration time of a credentials file; raises CredentialDocumentError when the file is
    invalid.
    """
    try:
        document = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        raise CredentialDocumentError("Credential file is invalid") from exc
    if not isinstance(document, dict):
        raise CredentialDocumentError("Credential file is invalid")
    return credential_expiration(document)


if __name__ == "__main__":
    sys.exit(main())
