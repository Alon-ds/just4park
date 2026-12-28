import json
from pathlib import Path

import pytest

from scripts.data_import.prepare_pricing_policy_v2 import validate_policy

POLICY = Path("data/tariffs/just4park_pricing_policy_v2_94.json")
# data/ is gitignored, so the owner's policy file is absent in CI and these checks run locally only.
requires_policy_file = pytest.mark.skipif(
    not POLICY.is_file(), reason="pricing policy data file is not in the repository"
)


@requires_policy_file
def test_policy_has_complete_week_and_required_pango_counts():
    result = validate_policy(json.loads(POLICY.read_text(encoding="utf-8")))
    assert result["records_count"] == 94
    assert result["pango_7_agorot"] == 28
    assert result["pango_1240_agorot"] == 3
    assert result["rds_write"] is False


@requires_policy_file
def test_policy_rejects_activation_flag():
    payload = json.loads(POLICY.read_text(encoding="utf-8"))
    payload["apply_allowed"] = True
    try:
        validate_policy(payload)
    except ValueError as exc:
        assert "staging-only" in str(exc)
    else:
        raise AssertionError("staging policy was accepted for activation")
