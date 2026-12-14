"""Run the owner policy through the calculator for every required scenario."""

from __future__ import annotations

import csv
import json
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from services.public_lots_service.services.pricing import Tariff, calculate_price

ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / "reports/audits/pricing_policy_v2_94_rds_change_set.json"
OUTPUT = ROOT / "reports/audits/pricing_policy_v2_exhaustive_results.csv"
TZ = ZoneInfo("Asia/Jerusalem")
DURATIONS = (15, 30, 60, 120, 180, 360, 720, 1440)
DAY_NAMES = ("sun", "mon", "tue", "wed", "thu", "fri", "sat")


def run() -> dict[str, int]:
    payload = json.loads(POLICY.read_text(encoding="utf-8"))
    failures: list[dict[str, object]] = []
    counts = {
        "total": 0,
        "valid_price": 0,
        "pango_estimate": 0,
        "average_estimate": 0,
        "legitimate_closed_or_restricted": 0,
        "unexpected_unavailable": 0,
        "incorrect_price": 0,
    }
    with OUTPUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=(
                "lot_id",
                "weekday",
                "entry_hour",
                "duration_minutes",
                "status",
                "amount_agorot",
                "source",
                "reason",
            ),
        )
        writer.writeheader()
        for lot in payload["records"]:
            rules = lot["rules"]
            schedule = lot["weekly_entry_schedule"]
            source = lot["pricing_label_he"]
            tariff = Tariff(
                hourly_agorot=None,
                estimate_only=True,
                source="https://policy.just4park.local/v2",
                currency="ILS",
                policy_rules=rules,
                policy_schedule=schedule,
            )
            for day_index, day in enumerate(DAY_NAMES):
                date = datetime(2026, 12, 6, tzinfo=TZ) + timedelta(days=day_index)
                for hour in range(24):
                    for duration in DURATIONS:
                        counts["total"] += 1
                        arrival = date.replace(hour=hour)
                        result = calculate_price(
                            duration_minutes=duration, tariff=tariff, arrival_at=arrival
                        )
                        if result.status == "estimated":
                            counts[
                                "pango_estimate"
                                if source == "פנגו"
                                else "average_estimate"
                                if any(
                                    r.get("origin") == "product_average_assumption"
                                    for r in rules.values()
                                )
                                else "valid_price"
                            ] += 1
                        elif (
                            result.status == "unavailable"
                            and result.reason == "no applicable policy window"
                        ):
                            counts["legitimate_closed_or_restricted"] += 1
                        elif result.status == "unavailable":
                            counts["unexpected_unavailable"] += 1
                        else:
                            counts["incorrect_price"] += 1
                        row = {
                            "lot_id": lot["lot_id"],
                            "weekday": day,
                            "entry_hour": hour,
                            "duration_minutes": duration,
                            "status": result.status,
                            "amount_agorot": result.total_agorot,
                            "source": source,
                            "reason": result.reason or "",
                        }
                        writer.writerow(row)
                        if (
                            result.status == "unavailable"
                            and result.reason != "no applicable policy window"
                        ):
                            failures.append(row)
        writer.writerow(
            {
                "lot_id": "__SUMMARY__",
                "weekday": "",
                "entry_hour": "",
                "duration_minutes": counts["total"],
                "status": json.dumps(counts, ensure_ascii=False, sort_keys=True),
                "amount_agorot": "",
                "source": "",
                "reason": "",
            }
        )
    return counts


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False, sort_keys=True))
