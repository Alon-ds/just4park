import json
from pathlib import Path

import pytest

from scripts.import_pricing_policy_v2 import prepare_policy_batch


POLICY = Path("reports/audits/pricing_policy_v2_94_rds_change_set.json")


def test_policy_batch_preserves_94_lots_and_pango_count() -> None:
    batch = prepare_policy_batch(json.loads(POLICY.read_text()), source_bytes=POLICY.read_bytes())
    assert len(batch.records) == 94
    assert sum(record.pricing_label_he == "פנגו" for record in batch.records) == 31
    assert batch.apply_allowed is False


def test_policy_batch_rejects_duplicate_lot() -> None:
    payload = json.loads(POLICY.read_text())
    payload["records"].append(payload["records"][0])
    with pytest.raises(ValueError, match="94|duplicate"):
        prepare_policy_batch(payload, source_bytes=b"invalid")
