# Dizengoff 95 demo lot (design, short)

Supersedes the client-side design in `2026-12-23-dizengoff-demo-lot-design.md` and its plan.

## Intent
The owner wants the neighbourhood-lot simulation to appear as a lot on Dizengoff Street next to the
square: a pin, a card, spot counts, a price and navigation, like any other lot.

## Goals
- A real `public_lots` record, `demo-dizengoff-95`, found by the normal search within its radius.
- Free and total spots follow the parking-spot simulation and use the normal availability evidence.
- Always labelled as a demo: name, card tag, pin title, price ("מחיר הדגמה") and `is_demo` in the API.
- One status rule for counted lots: free > 25% AVAILABLE, 1 spot to 25% LIMITED, 0 FULL.

## Non-goals
- No ranking boost, no new marker colour, no forecast model for the lot, not enabled in production.

## Approach
- **Database record**, because the owner chose it over client-side injection. Search, details and
  pricing then need no special path in the clients.
- **Seeded at service start**, not by a migration: a migration would write the demo record to every
  database, including production; a seed can depend on `DEMO_LOT_ENABLED` (default false).
- **Flag off hides it**: the row stays, but searches, details and quotes exclude it.
- **Sync**: every 5 s public-lots-service reads `GET /v1/cv/spots/counts` (internal key; `/lots`
  accepts only signed-in users). If that fails it uses the recorded loop of the same simulation; if
  that is missing too, availability becomes UNKNOWN with source "none".
- **One snapshot row**, source `simulation`, rewritten in place, so the poll does not grow the
  occupancy history. The demo lot is read from PostgreSQL even when municipal occupancy comes from S3.
- **Tariff**: 24 ₪ per started hour, 90 ₪ per 24 hours, invented, always "estimated".

## Known limits
- The simulation counts 513 spots, not 500. The card shows the simulation's own total.
- The API reports source "live" for both the live simulation and the recorded loop.

## Changing the numbers, and the real camera
Everything is at the top of `services/public_lots_service/services/demo_lot.py`: `DEMO_LOT` (name,
address, position, prices) and `FIXED_COUNTS` (`(free, total)` instead of the simulation). A real
camera replaces `read_counts` in the same file; the demo labels must then be removed deliberately.
