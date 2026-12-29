"""Evaluate extraction predictions against synthetic Appeals ticket ground truth.

No provider is invoked. Predictions must be supplied as JSONL to avoid presenting mock output
as live model accuracy. See `--help` for the record format.
"""

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path
from statistics import mean
from typing import Any

ROOT = Path(__file__).resolve().parents[2] / "benchmarks/appeals/synthetic_v1"
CRITICAL = ("ticket_number", "authority", "violation_date", "violation_reason")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
TIME_RE = re.compile(r"(?:[01]\d|2[0-3]):[0-5]\d")
AMOUNT_RE = re.compile(r"\d+(?:\.\d{1,2})?")


def _value(value: Any) -> Any:
    """The value of a field, whether given as a plain value or as an object with a value."""
    if isinstance(value, dict) and "value" in value:
        return value.get("value")
    return value


def _valid(field: str, value: Any) -> bool:
    """True when a value has the right format for its field (for example 5 to 15 digits for the
    ticket number, a valid date or time); an empty value is valid.
    """
    if value is None:
        return True
    if not isinstance(value, str):
        return False
    if field == "ticket_number":
        return bool(re.fullmatch(r"\d{5,15}", value))
    if field in ("violation_date", "payment_deadline"):
        return bool(DATE_RE.fullmatch(value))
    if field == "violation_time":
        return bool(TIME_RE.fullmatch(value))
    if field == "amount":
        return bool(AMOUNT_RE.fullmatch(value))
    return True


def evaluate(records: list[dict[str, Any]], predictions: list[dict[str, Any]]) -> dict[str, Any]:
    """Compare the extraction predictions with the ground truth of the synthetic tickets. It
    reports the accuracy of each field, how many values were missing, fabricated or invalid, and
    the latency, corrections and cost when given. No model is called.
    """
    by_id = {row.get("document_id"): row for row in predictions if isinstance(row, dict)}
    field_counts: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    expected_present = missing = fabricated = invalid_fields = total_fields = 0
    invalid_docs = 0
    latencies: list[float] = []
    corrections = corrected_candidates = 0
    costs: list[float] = []

    for record in records:
        prediction = by_id.get(record["id"], {})
        values = prediction.get("values", {})
        if not isinstance(values, dict):
            values = {}
            invalid_docs += 1
        if prediction.get("invalid_output") is True:
            invalid_docs += 1
        for field in record["ground_truth"]:
            expected = record["ground_truth"][field]
            actual = _value(values.get(field))
            total_fields += 1
            field_counts[field][1] += 1
            if actual == expected:
                field_counts[field][0] += 1
            if expected is not None:
                expected_present += 1
                missing += actual is None
            elif actual is not None:
                fabricated += 1
            if not _valid(field, actual):
                invalid_fields += 1
        latency = prediction.get("latency_ms")
        if isinstance(latency, int | float) and latency >= 0:
            latencies.append(float(latency))
        corrected = prediction.get("corrected_fields", [])
        if isinstance(corrected, list):
            corrections += len(set(corrected))
        corrected_candidates += sum(
            _value(values.get(k)) is not None for k in record["ground_truth"]
        )
        cost = prediction.get("provider_cost_usd")
        if isinstance(cost, int | float) and cost >= 0:
            costs.append(float(cost))

    accuracy = {
        field: correct / count if count else 0.0 for field, (correct, count) in field_counts.items()
    }
    critical_total = sum(field_counts[field][1] for field in CRITICAL)
    critical_correct = sum(field_counts[field][0] for field in CRITICAL)
    return {
        "document_count": len(records),
        "field_accuracy": accuracy,
        "critical_field_accuracy": critical_correct / critical_total if critical_total else 0.0,
        "missing_field_rate": missing / expected_present if expected_present else 0.0,
        "fabrication_rate": fabricated / total_fields if total_fields else 0.0,
        "invalid_output_rate": (invalid_docs + invalid_fields) / (len(records) + total_fields)
        if records
        else 0.0,
        "mean_extraction_latency_ms": mean(latencies) if latencies else None,
        "manual_correction_rate": corrections / corrected_candidates
        if corrected_candidates
        else 0.0,
        "provider_cost_usd": sum(costs) if costs else None,
        "metrics_provenance": "supplied predictions; no provider invocation performed by this runner",
    }


def main() -> None:
    """Command-line entry: takes the dataset and a JSONL file of predictions and prints the
    evaluation.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=ROOT / "ground_truth.json")
    parser.add_argument(
        "--predictions",
        type=Path,
        required=True,
        help="JSONL: document_id, values, optional latency_ms/corrected_fields/provider_cost_usd/invalid_output",
    )
    args = parser.parse_args()
    dataset = json.loads(args.dataset.read_text(encoding="utf-8"))
    prediction_rows = [
        json.loads(line)
        for line in args.predictions.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    print(json.dumps(evaluate(dataset["records"], prediction_rows), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
