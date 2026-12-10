from __future__ import annotations

import pytest

from scripts.import_legacy_gis_tariffs import validate_fingerprint_allowlist


def test_allowlist_rejects_unexpected_lot_and_fingerprint() -> None:
    allowed = {"tlv_2000": "a" * 64}
    with pytest.raises(ValueError, match="unexpected tariff fingerprint"):
        validate_fingerprint_allowlist({"tlv_2000": "b" * 64}, allowed)
    with pytest.raises(ValueError, match="unexpected lot IDs"):
        validate_fingerprint_allowlist({"tlv_9999": "a" * 64}, allowed)


def test_allowlist_requires_exact_lot_and_fingerprint_set() -> None:
    with pytest.raises(ValueError, match="missing allowlisted lot IDs"):
        validate_fingerprint_allowlist({}, {"tlv_2000": "a" * 64})
    validate_fingerprint_allowlist(
        {"tlv_2000": "a" * 64}, {"tlv_2000": "a" * 64}
    )
