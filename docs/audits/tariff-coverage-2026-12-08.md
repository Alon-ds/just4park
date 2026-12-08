# Tariff coverage report — 2026-12-08

## Headline

- Registered public lots: **145**
- Lots with any seeded tariff evidence: **9** (6.2%)
- Lots with **verified** tariff (calculable exact price): **0**
- Lots with **unverified** indicative evidence: **9**
- Lots with **conflicting** sources (operator vs GIS): see note on tlv_11
- Lots with **no evidence**: **136** (93.8%)

Zero fully verified calculable tariffs remain because the authoritative operator
pages all state that *entrance signage controls the actual charge*. Promoting
evidence from unverified → verified requires an on-site inspection that none of
us can perform from here.

## What is seeded (9 records on rehearsal DB)

| Lot | Operator | Shape | Hourly / Entry | Daily cap | Status |
|---|---|---|---|---|---|
| tlv_21 Arlozorov Park & Ride | Ahuzot HaHof | entry | 3600 agorot / 24h | - | unverified |
| tlv_22 Station Park & Ride | Ahuzot HaHof | entry | 3600 agorot / 24h | - | unverified |
| tlv_13 Golda | Ahuzot HaHof | hourly | 2400 ag/hr, per-minute | - | unverified |
| tlv_170 Rothschild | Ahuzot HaHof | hourly | 2400 ag/hr, per-minute | - | unverified |
| tlv_11 Tel Nordau | Ahuzot HaHof | hourly | 2400 ag/hr, per-minute | - | unverified (conflicts with GIS ILS 16/hr) |
| tlv_42 Culture Hall | Ahuzot HaHof | hourly | 2400 ag/hr, per-minute | - | unverified |
| tlv_48 Carmel 1 | Ahuzot HaHof | hourly | 2400 ag/hr, per-minute | - | unverified |
| tlv_66 Sheraton | Ahuzot HaHof | hourly | 2400 ag/hr, per-minute | - | unverified |
| tlv_19 Solalim | (GIS only) | hourly | 2000 ag/hr, 60-min inc | - | unverified |

## Classification bucket counts

| Bucket | Count |
|---|---|
| Verified calculable | 0 |
| Qualified published estimate (entry) | 2 (tlv_21, tlv_22) |
| Qualified published estimate (hourly) | 7 |
| Conflicting published estimate (operator ≠ GIS) | 1 (tlv_11) |
| Missing evidence | 136 |
| Expired evidence | 0 |

## Conflict log

- **tlv_11 Tel Nordau**: GIS layer reports ILS 16/hr; Ahuzot HaHof operator page reports ILS 24/hr. Both sources preserved. No promotion is possible until the conflict is resolved at the lot entrance.
- Entrance-signage clause on operator pages: all 8 Ahuzot HaHof lots state that posted signage overrides the published rate. Treat all current promotions as *qualified published estimate*, not *verified calculable*.

## Priority gap list (user plan Phase 10)

Lots named in the plan that have **no evidence yet**:
- Habima
- Dizengoff Square
- Givon
- HaTachana
- Azrieli
- Sarona
- Carmel Market (tlv_48 Carmel 1 is seeded; "Carmel Market" is a separate lot — unmapped)
- Tel Aviv Port

Rothschild (tlv_170) is covered.

## Pricing engine readiness

The deterministic engine already handles:
- Hourly billing with 5/10/12/15/20/30/60-minute increments.
- Entry-fee billing with validity window + free grace minutes.
- Daily caps (entry, rolling_24_hours).
- Integer agorot throughout.
- Fail-closed on unknown provenance (never returns 0).

57 pricing + tariff + contract tests pass. The engine is ahead of the data.

## Next actions that do not need a site visit

1. Re-fetch all 145 lot pages from Ahuzot HaHof and the Tel Aviv GIS layer, store as evidence rows (adds 136 records, all unverified).
2. For lots whose operator page gives an **unambiguous flat entry fee**, publish the price in the product as a "qualified published estimate" with a visible disclaimer, not as a verified price.
3. For lots with conflicting sources, surface both in the audit UI with the conflict reason; the product stays fail-closed (no price shown).

Nothing here promotes evidence to verified without an on-site check.
