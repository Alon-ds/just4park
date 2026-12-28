---
name: just4park-live-data
description: Verify and change Just4Park GIS ingestion, parking availability, forecast history, database persistence, or public-lots API behavior.
---

# Just4Park live parking data

Use `services/public_lots_service/services/gis_client.py` as the provider boundary and keep layer 970 field names explicit.

Preserve these invariants:

- Live availability comes from provider status and provider observation time.
- `fetched_at` records transport time and cannot make an old observation fresh.
- Operational status maps to `UNKNOWN` availability.
- Raw tariff wording is preserved alongside optional comparable numeric fields.
- Camera-enabled lots retain camera capacity, status, and exact free-space counts during GIS refresh.
- Forecast bins use unique real observations. They exclude sample, unknown, and closed records and require at least three samples.
- API, database, and frontend fields must agree for the same lot.

Run `scripts/ops/check_live_lots.py` against a local development database after migrations. Run public-lots, integration, migration, lint, and type checks before completion.
