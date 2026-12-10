# Search V3.1 canonical identity audit

**Workspace:** `/Users/alon/just4park`  
**Branch:** `devloper`  
**Database scope:** local `just4park` database, transaction `READ ONLY`  
**No data rows or runtime services were changed.**

## Evidence

- Database identity: `just4park`, role `postgres`, `transaction_read_only=on`.
- Inventory: 145 `public_lots`, 148 `parking_tariffs`, 12,602 `occupancy_snapshots`; newest local occupancy fetch `2026-12-10T07:05:39.437218Z`.
- Active-source identity set: 94 GIS IDs from the exact latest manifest/raw version described in the pricing reconciliation CSV. The bucket had 42 manifest versions; latest remained the 14:04 UTC object version recorded there.
- Matching normalized names were grouped across all 145 database records using Unicode NFKC, case folding, and removal of punctuation/spacing. This yielded 31 two-record candidate pairs (62 records).
- Each pair's addresses, coordinate distance, current GIS membership, tariff fingerprints/status, occupancy history, direct foreign-key references, and historical outbox payload appearances are in `search_v3_1_canonical_identity_audit_2026-12-10.csv`.

## Recommendation rule

A pair is recommended for logical merge only when normalized names and trimmed addresses match, exactly one source ID is in the active GIS set, and the coordinate separation is at most 100 m. Pairs over 100 m remain manual review even when name/address and active-source evidence align. Different addresses or ambiguous active membership are manual review. The 100 m review threshold is a conservative audit rule; it does not assert that the points are interchangeable for routing.

Results: 25 high-confidence logical-merge candidates; 3 medium-confidence spatial-review pairs; 3 low-confidence address/identity-review pairs. Every proposed canonical ID is the pair member present in the active GIS cycle. All 25 mapped aliases have historical occupancy rows and are retained; no physical merge/delete occurred.

## Dependencies

Direct FK dependencies in the inspected schema are `gate_events.lot_id`, `lot_stats.lot_id`, `occupancy_snapshots.lot_id`, and `parking_tariffs.lot_id`. Their per-record counts and delete rules are included in the CSV. Historical `gis_archive_outbox.payload.records[*].lot_id` references have no FK; per-lot cycle counts are also included. Tariff rows in this inventory remain `unverified`; their presence is identity evidence, not price verification.

## Search behavior

The resolver applies the 25 reviewed alias mappings to spatial candidate rows before occupancy fetch, hard constraints, shortlist, routes, prediction, pricing, and ranking. It keeps one candidate under the canonical ID and uses current canonical occupancy/pricing IDs. It does not modify stored records. The six manual-review pairs are not collapsed.
