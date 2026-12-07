# Parking pricing API contract

This document describes the shared pricing contract for the frontend and
Search V2. The same verified-tariff resolver and calculator serve both paths.

## Standalone quote

`POST /v1/pricing/quote` accepts:

```json
{
  "lot_or_listing_id": "lot-id",
  "arrival_at": "2030-01-01T08:00:00+02:00",
  "exit_at": "2030-01-01T10:00:00+02:00",
  "tariff_version": null
}
```

`arrival_at` and `exit_at` must include time zones, and exit must be later than
arrival. `tariff_version` is an optional integer version scoped to the requested
lot. When omitted, the service selects the newest unambiguous verified tariff
effective for the full stay. A requested version is accepted only when it is
the selected current version for that stay; a stale, conflicting or
not-effective version returns an unavailable quote.

The response contains the requested lot and time window, nullable
`total_agorot`, `currency`, line items, tariff source and URL, effective dates,
verification timestamp, observation timestamp, applied tariff rules, explicit
limitations, duration, billing policy, midnight/weekend flags, calculation
status, tariff confidence, expiry, and an optional unavailable reason.
`calculation_status` describes the result (`exact`, `estimated`, or
`unavailable`); `tariff_confidence` describes the evidence (`verified`,
`published_estimate`, `partial`, or `unknown`). The two fields are independent.
Only an exact result backed by a verified, effective, unambiguous tariff is
eligible for hard budget filtering. Unknown, unverified, stale-effective,
conflicting, or unsupported tariffs return `total_agorot: null` and no price
line items. `published_estimate` is reserved for a source-backed tariff with
sufficient calculation terms; it is not currently emitted by the service.
Concurrently effective verified records from independent sources must agree on
rules and discounts. The resolver preserves each source record and abstains on
disagreement; a newer observation supersedes an older version only within the
same source identity. Zero is a valid exact total and is distinct from null.

Example response for a synthetic test tariff of ILS 10/hour and a two-hour
stay:

```json
{
  "id": "synthetic-quote-id",
  "lot_or_listing_id": "lot-id",
  "arrival_at": "2030-01-01T08:00:00+02:00",
  "exit_at": "2030-01-01T10:00:00+02:00",
  "total_agorot": 2000,
  "currency": "ILS",
  "line_items": [{"label": "Parking tariff", "amount_agorot": 2000}],
  "tariff_source": "Synthetic verified test tariff",
  "tariff_source_url": "https://example.org/synthetic-tariff",
  "tariff_effective_from": "2030-01-01",
  "tariff_effective_until": "2030-12-31",
  "duration_minutes": 120,
  "billing_policy": "hourly",
  "calculated_at": "2030-01-01T06:00:00Z",
  "spans_midnight": false,
  "spans_weekend": false,
  "calculation_status": "exact",
  "valid_until": "2030-01-01T06:05:00Z",
  "unavailable_reason": null
}
```

This example is test-only and does not describe a production lot price. Its ID
and timestamps are illustrative.

## Search V2

`POST /v1/lots/search/v2` uses each candidate's own `parking_arrival_at` and
resolved exit time (`exit_at`, or arrival plus `duration_minutes`). It returns a
separate `price` object per recommendation with nullable `total_agorot`, status,
billed hours, cap information, source provenance, applied rules, limitations,
observation timestamp, tariff confidence, and an unavailable reason. A
request-level
arrival time is shared only when the caller supplied one; route-derived arrival
times remain candidate-specific.

Pricing lookup or calculation failure degrades that candidate's `price` to
unavailable while retaining its current occupancy and forecast. Prediction
failure leaves price calculation available. Forecast probabilities never
change a tariff or price.

## Supported verified rule shapes

- Flat hourly rates with explicit increments that divide an hour and price to
  an exact whole number of agorot (including per-minute and quarter-hour rates).
- Explicit entry fees with a validity window.
- An explicit free-stay threshold, with the free rule applied only when the
  complete stay is within that threshold.
- Explicit entry or rolling-24-hour caps for hourly tariffs.

The resolver rejects unsupported or ambiguous schedules, resident discounts,
day/night bands, weekend/holiday rules, and tariffs without a verified source,
verification timestamp, and effective date. It never turns a raw GIS value or a
missing rate into a price.

## Frontend types

The TypeScript request and response interfaces are defined in
`frontend/src/lib/pricing-contract.ts`. They mirror
`PriceQuoteRequestSchema` and `PriceQuoteSchema` in
`services/shared/schemas/pricing_contract.py`. Search V2 contracts are defined
in `services/shared/schemas/search_v2.py` and consumed by the existing
frontend search types.
