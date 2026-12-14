"""Explicitly opted in, two request Sonnet evaluation on the guarded test database."""

import json
import os
from pathlib import Path

import httpx
import pytest

from services.appeals_service.services import drafting
from services.shared.config import settings
from tests.appeals_service.conftest import ANSWERS_BODY, FIELDS_BODY, FakeExtractor, upload


@pytest.mark.skipif(
    os.getenv("APPEALS_V10_PAID_EVAL_AUTHORIZED") != "yes",
    reason="requires explicit three request owner authorization",
)
async def test_v10_two_request_api_evaluation(
    client: httpx.AsyncClient, fake_extractor: FakeExtractor, monkeypatch: pytest.MonkeyPatch
) -> None:
    ledger_path = Path(os.environ["APPEALS_V10_EVAL_LEDGER_PATH"])
    assert ledger_path.is_absolute()
    for key, value in {
        "APPEALS_EXTRACTION_PROVIDER": "disabled",
        "APPEALS_DRAFTING_PROVIDER": "bedrock",
        "APPEALS_BEDROCK_DRAFTING_ENABLED": True,
        "APPEALS_DRAFTING_MODEL": "us.anthropic.claude-sonnet-5",
        "APPEALS_REVISION_MODEL": "us.anthropic.claude-sonnet-5",
        "APPEALS_BEDROCK_BUDGET_LEDGER_PATH": str(ledger_path),
        "APPEALS_BEDROCK_MAX_REQUESTS": 4,
        "APPEALS_BEDROCK_MAX_ESTIMATED_COST_USD": 5.0,
        "APPEALS_BEDROCK_MAX_INPUT_TOKENS": 20000,
        "APPEALS_BEDROCK_MAX_OUTPUT_TOKENS": 6000,
        "APPEALS_BEDROCK_INPUT_PRICE_PER_MILLION": 2.2,
        "APPEALS_BEDROCK_OUTPUT_PRICE_PER_MILLION": 11.0,
    }.items():
        monkeypatch.setattr(settings, key, value)
    before = drafting.bedrock_budget.snapshot_for(settings)[0] if ledger_path.exists() else 0
    assert before < 4
    assert drafting.LEGAL_PROMPT_VERSION == "israeli-parking-legal-agent-v1.0-rc1"
    created = await upload(client)
    assert created.status_code == 201
    appeal_id = created.json()["id"]
    assert (
        await client.put(f"/v1/appeals/{appeal_id}/fields", json=FIELDS_BODY)
    ).status_code == 200
    assert (
        await client.put(f"/v1/appeals/{appeal_id}/answers", json=ANSWERS_BODY)
    ).status_code == 200
    first = await client.post(f"/v1/appeals/{appeal_id}/drafts", json={"provider": "bedrock"})
    assert first.status_code == 201, first.text
    initial = first.json()["draft"]
    assert initial["generation_metadata"]["provider"] == "bedrock", initial["generation_metadata"]
    assert initial["generation_metadata"]["prompt_version"] == drafting.LEGAL_PROMPT_VERSION
    assert drafting.bedrock_budget.snapshot_for(settings)[0] == before + 1
    if before + 1 >= 4:
        print(json.dumps({"initial": initial}, ensure_ascii=False))
        return
    revised_response = await client.post(
        f"/v1/appeals/{appeal_id}/drafts/revise",
        json={"action": "formal", "draft_id": initial["id"], "text_hash": initial["text_hash"]},
    )
    assert revised_response.status_code == 201, revised_response.text
    revised = revised_response.json()["draft"]
    assert revised["generation_metadata"]["provider"] == "bedrock"
    assert revised["version"] == initial["version"] + 1
    assert not revised["approved"]
    assert drafting.bedrock_budget.snapshot_for(settings)[0] == 2
    print(json.dumps({"initial": initial, "revision": revised}, ensure_ascii=False))
