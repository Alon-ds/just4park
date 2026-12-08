"""Regression tests for the canonical runtime launcher and release gate.

These tests only parse the shell scripts; they never launch Docker. The
purpose is to catch regressions where someone silently drops the AWS
routing configuration from a future release.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"


def _read(name: str) -> str:
    return (SCRIPTS_DIR / name).read_text()


@pytest.fixture(scope="module")
def launcher_body() -> str:
    return _read("canonical_runtime_up.sh")


@pytest.fixture(scope="module")
def gate_body() -> str:
    return _read("canonical_release_gate.sh")


REQUIRED_PUBLIC_LOTS_CONFIG = (
    "AWS_REGION=us-east-1",
    "AWS_LOCATION_API_KEY_FILE=",
    "SEARCH_V2_ROUTING_ENABLED=true",
    "SEARCH_V2_ROUTE_CALLS_PER_DAY=2000",
)


def test_launcher_configures_aws_routing_for_public_lots(launcher_body: str) -> None:
    for fragment in REQUIRED_PUBLIC_LOTS_CONFIG:
        assert fragment in launcher_body, f"launcher must configure {fragment!r} for public-lots"


def test_launcher_mounts_credentials_read_only(launcher_body: str) -> None:
    assert re.search(
        r"-v\s+\"\$\{AWS_HOST_DIR\}:\$\{AWS_CONTAINER_DIR\}:ro\"", launcher_body
    ), "AWS credential directory must be bind-mounted read-only"


def test_launcher_uses_unless_stopped_restart_policy(launcher_body: str) -> None:
    assert (
        "--restart unless-stopped" in launcher_body
    ), "canonical containers must survive a Docker daemon restart"


def test_launcher_preserves_previous_container_as_rollback(launcher_body: str) -> None:
    assert "docker rename" in launcher_body, "launcher must rename, never remove"
    # No `docker rm` / `docker rmi` / `docker volume rm` invocations.
    assert not re.search(
        r"^\s*docker\s+rm\b", launcher_body, flags=re.MULTILINE
    ), "launcher must never remove containers"
    assert not re.search(r"^\s*docker\s+rmi\b", launcher_body, flags=re.MULTILINE)
    assert not re.search(r"docker\s+volume\s+rm\b", launcher_body)


def test_launcher_only_mounts_aws_on_public_lots(launcher_body: str) -> None:
    # Guard: the mount block must live inside the public-lots branch.
    assert re.search(
        r"if\s+\[\s+\"\$\{service\}\"\s+=\s+\"public-lots\"\s+\]",
        launcher_body,
    ), "AWS mount must be gated on service == public-lots"


def test_release_gate_checks_routing_flag_and_key(gate_body: str) -> None:
    assert "SEARCH_V2_ROUTING_ENABLED" in gate_body
    assert "AWS_LOCATION_API_KEY_FILE" in gate_body
    assert "driving-eta" in gate_body
    assert "search/v2" in gate_body
    assert "routing_active" in gate_body
    assert "walking" in gate_body
    assert "amazon_location_routes" in gate_body


def test_release_gate_requires_user_id(gate_body: str) -> None:
    assert "J4P_RELEASE_GATE_USER_ID" in gate_body


def test_no_secrets_in_scripts() -> None:
    # Guard: catch an accidentally committed API key or a hard-coded
    # production secret. The dev secrets (local-candidate-*) are allowed.
    for name in (
        "canonical_runtime_up.sh",
        "canonical_release_gate.sh",
        "canonical_runtime_rollback.sh",
    ):
        body = _read(name)
        # Rough heuristic: any long hex/base64 blob that is not a known
        # dev placeholder should not appear.
        for match in re.findall(r"[A-Za-z0-9+/_-]{40,}", body):
            allowed = (
                "local-candidate",
                "just4park",
                "amazon_location",
                "host.docker.internal",
                "canonical",
                "runtime",
            )
            assert any(
                a in match for a in allowed
            ), f"suspicious high-entropy token in {name}: {match!r}"
