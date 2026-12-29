"""Isolated Boto3 session for the scoped S3 role over credential_process.

This deliberately leaves process-wide AWS environment variables alone so the
Amazon Location routing client can keep its separate authentication path.
"""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from typing import Any

import boto3
import botocore.session
from botocore.config import Config

from services.shared.config import settings


def create_s3_session(
    *,
    profile: str | None = None,
    config_file: str | Path | None = None,
    credentials_file: str | Path | None = None,
) -> boto3.Session:
    """Create a private session reading only the approved S3 role/profile config."""
    selected_profile = profile or settings.AWS_S3_CREDENTIAL_PROFILE
    selected_config = Path(config_file or settings.AWS_S3_CONFIG_FILE)
    selected_credentials = Path(credentials_file or settings.AWS_S3_CREDENTIALS_FILE)
    if not selected_config.is_file() or not os.access(selected_config, os.R_OK):
        raise RuntimeError("S3 credential_process configuration is missing or unreadable")
    if not selected_credentials.exists() or not os.access(selected_credentials, os.R_OK):
        raise RuntimeError("S3 credentials file is missing or unreadable")

    core = botocore.session.get_session()
    core.set_config_variable("profile", selected_profile)
    core.set_config_variable("config_file", str(selected_config))
    core.set_config_variable("credentials_file", str(selected_credentials))
    resolver = core.get_component("credential_provider")
    # Environment credentials are intentionally excluded from this private S3
    # session so they cannot shadow the verified custom-process provider.
    resolver.remove("env")
    return boto3.Session(botocore_session=core)


def s3_credentials_status(session: boto3.Session | None = None) -> dict[str, Any]:
    """Return safe credential diagnostics without returning any credential values."""
    selected = session or create_s3_session()
    credentials = selected.get_credentials()
    if credentials is None:
        return {"available": False, "provider": None, "expires_at": None}
    # Resolve deferred process/assume-role credentials now, while discarding the
    # frozen value. This makes readiness prove acquisition without exposing keys.
    credentials.get_frozen_credentials()
    expiry: datetime | None = getattr(credentials, "_expiry_time", None)
    return {
        "available": True,
        "provider": credentials.method,
        "expires_at": expiry.isoformat() if expiry else None,
    }


def create_s3_client(*, region: str | None = None, session: boto3.Session | None = None):
    """Create an S3 client (retrying up to 5 times) and check that it uses the approved scoped
    credentials: the expected provider and, when a role name is configured, the matching assumed
    IAM role. Raises RuntimeError otherwise, so data is never read or written with the wrong
    identity.
    """
    selected = session or create_s3_session()
    client = selected.client(
        "s3",
        region_name=region or settings.AWS_REGION,
        config=Config(retries={"total_max_attempts": 5, "mode": "standard"}),
    )
    status = s3_credentials_status(selected)
    expected_role = settings.AWS_S3_EXPECTED_ROLE_NAME.strip()
    accepted_providers = {"assume-role"} if expected_role else {"custom-process", "assume-role"}
    if not status["available"] or status["provider"] not in accepted_providers:
        raise RuntimeError("S3 session did not resolve the approved scoped credentials")
    if expected_role:
        identity = selected.client(
            "sts", region_name=region or settings.AWS_REGION
        ).get_caller_identity()
        if f":assumed-role/{expected_role}/" not in identity.get("Arn", ""):
            raise RuntimeError("S3 session resolved credentials for an unexpected IAM role")
    return client
