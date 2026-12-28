"""Build the development-only synthetic Friday-Sunday estimates from the real aggregate.

Usage: python scripts/seed/build_synthetic_weekend.py REAL_AGGREGATE.json OUT.json [LOT_IDS.json]

LOT_IDS.json is an optional JSON list of every lot id; lots without history get a regional estimate.

The output is an ESTIMATE (see services/public_lots_service/services/synthetic_weekend.py),
is refused by the service when ENV != 'dev', and must never be uploaded or merged into the
real historical aggregate.
"""

from __future__ import annotations

import json
import sys

from services.public_lots_service.services.synthetic_weekend import build_synthetic_weekend


def main(argv: list[str]) -> int:
    """Command-line entry: read the real historical aggregate and write the synthetic Friday to
    Sunday estimates (development only), optionally for a list of lot ids. Returns a non-zero
    code on wrong arguments or a wrong input file.
    """
    if len(argv) not in (3, 4):
        print(__doc__)
        return 2
    with open(argv[1], encoding="utf-8") as handle:
        real = json.load(handle)
    if real.get("schema") != "historical_availability_aggregate_v1":
        print("input is not the real historical availability aggregate")
        return 1
    lot_ids = None
    if len(argv) == 4:
        with open(argv[3], encoding="utf-8") as ids:
            lot_ids = [str(i) for i in json.load(ids)]
    artifact = build_synthetic_weekend(real, lot_ids)
    with open(argv[2], "w", encoding="utf-8") as handle:
        json.dump(artifact, handle)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
