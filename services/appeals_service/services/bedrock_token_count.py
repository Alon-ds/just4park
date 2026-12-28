"""Free, SigV4-signed Mantle token counting for explicitly selected models.

Bedrock Runtime CountTokens does not support this model. A failed Mantle count
must prevent the subsequent paid Converse request.
"""

from __future__ import annotations

import base64
import json
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import boto3
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest

from services.appeals_service.services.bedrock_budget import BedrockBudgetExceeded


def _count_payload(*, region: str, model_id: str, payload: dict[str, Any]) -> int:
    """Ask the AWS token-counting endpoint (signed request) how many input tokens a request has.
    Only the verified region and models are allowed.
    """
    mantle_models = {
        "us.anthropic.claude-sonnet-5-5": "anthropic.claude-sonnet-5-5",
        "us.anthropic.claude-sonnet-5": "anthropic.claude-sonnet-5",
    }
    if region != "us-east-1" or model_id not in mantle_models:
        raise BedrockBudgetExceeded("unverified_count_target")
    credentials = boto3.Session().get_credentials()
    if credentials is None:
        raise BedrockBudgetExceeded("token_count_credentials_unavailable")
    payload = {"model": mantle_models[model_id], **payload}
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    url = f"https://bedrock-mantle.{region}.api.aws/anthropic/v1/messages/count_tokens"
    signed = AWSRequest(
        method="POST",
        url=url,
        data=body,
        headers={"Content-Type": "application/json", "anthropic-version": "2023-06-01"},
    )
    SigV4Auth(credentials.get_frozen_credentials(), "bedrock-mantle", region).add_auth(signed)
    try:
        with urlopen(
            Request(url, data=body, headers=dict(signed.headers), method="POST"), timeout=10
        ) as response:  # noqa: S310 - fixed AWS endpoint
            count = json.load(response).get("input_tokens")
    except HTTPError as exc:
        if exc.code == 404:
            raise BedrockBudgetExceeded("token_count_model_unavailable") from exc
        if exc.code == 403:
            raise BedrockBudgetExceeded("token_count_access_denied") from exc
        raise BedrockBudgetExceeded("token_count_provider_failure") from exc
    except (URLError, TimeoutError, ValueError) as exc:
        raise BedrockBudgetExceeded("token_count_provider_failure") from exc
    if not isinstance(count, int) or count < 1:
        raise BedrockBudgetExceeded("token_count_unavailable")
    return count


def count_mantle_tokens(
    *,
    region: str,
    model_id: str,
    system: list[dict[str, str]],
    messages: list[dict[str, Any]],
    tool_config: dict[str, Any],
) -> int:
    """Count the input tokens of a text request: the system text, the messages and the tool
    definition.
    """
    tool = tool_config["tools"][0]["toolSpec"]
    payload = {
        "system": "\n".join(block["text"] for block in system),
        "messages": [
            {
                "role": item["role"],
                "content": [{"type": "text", "text": block["text"]} for block in item["content"]],
            }
            for item in messages
        ],
        "tools": [
            {
                "name": tool["name"],
                "description": tool["description"],
                "input_schema": tool["inputSchema"]["json"],
            }
        ],
        "tool_choice": {"type": "tool", "name": tool["name"]},
        # Keep Mantle's Anthropic Messages payload aligned with Converse's
        # additionalModelRequestFields.  Forced structured output requires
        # thinking to be explicitly disabled for Sonnet 5.
        "thinking": {"type": "disabled"},
    }
    return _count_payload(region=region, model_id=model_id, payload=payload)


def count_mantle_multimodal_tokens(
    *,
    region: str,
    model_id: str,
    content_type: str,
    data: bytes,
    prompt: str,
) -> int:
    """Count the input tokens of a request that has a ticket file (image or PDF) and a prompt."""
    if content_type not in {"image/jpeg", "image/png", "image/webp", "application/pdf"}:
        raise BedrockBudgetExceeded("unsupported_multimodal_count_type")
    media_type = content_type
    block_type = "document" if content_type == "application/pdf" else "image"
    payload = {
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": block_type,
                        "source": {
                            "type": "base64",
                            "media_type": media_type,
                            "data": base64.b64encode(data).decode("ascii"),
                        },
                    },
                    {"type": "text", "text": prompt},
                ],
            }
        ],
    }
    return _count_payload(region=region, model_id=model_id, payload=payload)
