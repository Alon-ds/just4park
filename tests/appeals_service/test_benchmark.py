import json
from pathlib import Path

import pytest

from scripts.appeals.appeals_benchmark import evaluate

DATASET = Path(__file__).resolve().parents[2] / "benchmarks/appeals/synthetic_v1/ground_truth.json"


def test_synthetic_dataset_has_twenty_watermarked_format_varied_documents() -> None:
    dataset = json.loads(DATASET.read_text(encoding="utf-8"))
    records = dataset["records"]
    assert dataset["synthetic_only"] is True
    assert len(records) >= 20
    assert {record["content_type"] for record in records} == {"application/pdf", "image/png"}
    assert {record["transform"] for record in records} >= {"pdf", "rotated", "blurred", "clean"}
    assert {record["language"] for record in records} == {"he", "en"}
    assert all((DATASET.parent / record["file"]).is_file() for record in records)
    assert any(None in record["ground_truth"].values() for record in records)
    assert any(record["ground_truth"]["ticket_number"].startswith("0") for record in records)
    assert any(record["prompt_injection_fixture"] for record in records)


def test_benchmark_metrics_are_deterministic_and_do_not_claim_live_accuracy() -> None:
    dataset = json.loads(DATASET.read_text(encoding="utf-8"))
    record = dataset["records"][0]
    truth = record["ground_truth"]
    prediction = {
        "document_id": record["id"],
        "values": truth,
        "latency_ms": 125,
        "corrected_fields": ["amount"],
        "provider_cost_usd": 0.0,
    }
    metrics = evaluate([record], [prediction])
    assert metrics["document_count"] == 1
    assert all(value == 1 for value in metrics["field_accuracy"].values())
    assert metrics["critical_field_accuracy"] == 1
    assert metrics["mean_extraction_latency_ms"] == 125
    assert metrics["provider_cost_usd"] == 0
    assert "no provider invocation" in metrics["metrics_provenance"]


@pytest.mark.parametrize("actual", [123, [], {}])
def test_benchmark_marks_wrong_output_types_invalid(actual) -> None:
    dataset = json.loads(DATASET.read_text(encoding="utf-8"))
    record = dataset["records"][0]
    values = dict(record["ground_truth"])
    values["ticket_number"] = actual
    metrics = evaluate([record], [{"document_id": record["id"], "values": values}])
    assert metrics["invalid_output_rate"] > 0
