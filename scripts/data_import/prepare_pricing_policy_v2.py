"""Validate the owner pricing policy and prepare a non-destructive RDS change set.

The policy is deliberately staging-only (``apply_allowed`` is false).  This
command never writes RDS; it emits a deterministic JSON change set that can be
reviewed and imported after approval.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_POLICY = ROOT / "data/tariffs/just4park_pricing_policy_v2_94.json"


def validate_policy(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate the owner's pricing policy: exactly 94 lots, no repeated or invalid lot id, and
    still staging-only (writing not allowed). Returns a deterministic change set for review.
    """
    lots = payload.get("lots")
    if payload.get("record_count") != 94 or not isinstance(lots, list) or len(lots) != 94:
        raise ValueError("policy must contain exactly 94 lots")
    if payload.get("apply_allowed") is not False:
        raise ValueError("policy must remain staging-only (apply_allowed=false)")
    seen: set[str] = set()
    pango: list[dict[str, Any]] = []
    changes: list[dict[str, Any]] = []
    for lot in lots:
        lot_id = lot.get("lot_id")
        if not isinstance(lot_id, str) or lot_id in seen:
            raise ValueError(f"invalid or duplicate lot_id: {lot_id!r}")
        seen.add(lot_id)
        schedule = lot.get("weekly_entry_schedule")
        if not isinstance(schedule, dict) or set(schedule) != {
            "sun",
            "mon",
            "tue",
            "wed",
            "thu",
            "fri",
            "sat",
        }:
            raise ValueError(f"{lot_id}: weekly schedule must cover all seven days")
        rules = lot.get("rules")
        if not isinstance(rules, dict) or not rules:
            raise ValueError(f"{lot_id}: rules are missing")
        for day, windows in schedule.items():
            if not isinstance(windows, list) or not windows:
                raise ValueError(f"{lot_id}: {day} has no entry window")
            for window in windows:
                if (
                    not {"start", "end", "rule_id"} <= window.keys()
                    or window["rule_id"] not in rules
                ):
                    raise ValueError(f"{lot_id}: invalid {day} entry window")
        label = lot.get("pricing_label_he")
        pango_rule = rules.get("pango")
        if label == "פנגו":
            if not isinstance(pango_rule, dict):
                raise ValueError(f"{lot_id}: Pango label without pango rule")
            pango.append(lot)
        changes.append(
            {
                "lot_id": lot_id,
                "name": lot.get("name"),
                "pricing_label_he": label,
                "rules": rules,
                "weekly_entry_schedule": schedule,
            }
        )
    pango_7 = sum(1 for lot in pango if lot["rules"]["pango"].get("amount_agorot") == 700)
    pango_1240 = sum(1 for lot in pango if lot["rules"]["pango"].get("amount_agorot") == 1240)
    if len(pango) != 31 or pango_7 != 28 or pango_1240 != 3:
        raise ValueError(
            f"Pango counts mismatch: total={len(pango)}, 700={pango_7}, 1240={pango_1240}"
        )
    digest = hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return {
        "policy_sha256": digest,
        "records": changes,
        "records_count": 94,
        "pango_7_agorot": pango_7,
        "pango_1240_agorot": pango_1240,
        "rds_write": False,
        "approval_required": True,
    }


def main() -> None:
    """Command-line entry: read the policy, validate it and write the change set to the output
    file. It never writes the database.
    """
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=DEFAULT_POLICY)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    payload = json.loads(args.input.read_text(encoding="utf-8"))
    result = validate_policy(payload)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                k: result[k]
                for k in (
                    "records_count",
                    "pango_7_agorot",
                    "pango_1240_agorot",
                    "rds_write",
                    "approval_required",
                )
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
