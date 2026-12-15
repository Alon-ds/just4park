# Driver booking calendar (Airbnb-style) - design

Date: 2026-12-15 · Branch: `devloper` · Status: awaiting owner approval

## Intent

A driver opening a private parking listing (`/parking/:listingId`) should book it the way a
guest books an Airbnb stay: a large monthly calendar, taken dates impossible to miss and
impossible to click, pick a start and an end on the calendar, see the price, book.
The owner wants this "one to one like Airbnb". The demo listings must look alive, so every
demo host gets random bookings and a closed week, visible on the calendar.

## Goals

- Each calendar day has two bookable slots: **day** (07:00-19:00) and **night**
  (19:00-07:00 next morning, Asia/Jerusalem). The driver first picks day or night.
- The driver then picks a range of dates by clicking a start date and an end date, from one
  day up to one year (365 days). Two-month view on desktop, one month on mobile, like Airbnb.
- Slots booked by anyone show in **strong, prominent blue** and cannot be selected.
- Slots the owner has not opened (blocked) show grey with a strike-through and cannot be selected.
- A range that crosses a blue or grey date cannot be completed (Airbnb behaviour: dates past the
  first unavailable date become unclickable once a start date is chosen).
- Side panel (sticky, Airbnb-like): selected dates, number of days/nights, price breakdown,
  total, "להזמנה" button.
- Demo: every demo listing gets random confirmed bookings over the next ~3 months from the demo
  drivers, plus one fully closed week next month.

## Non-goals

- No hour picking for the driver. Hourly packages remain in the system but are not offered in
  this calendar.
- No change to the host calendar (`HostAvailabilityCalendar`) in this work.
- No payment changes.

## Anti-goals

- The driver must never see who booked, booking ids, prices other people paid, or any personal
  data. The calendar exposes only "this slot is taken".
- A driver must never be able to book a slot the calendar shows as taken, and the calendar must
  not show "free" on a slot the server would refuse.

## Constraints found in the code

- Bookings are one contiguous `[start_at, end_at)` interval. A week of "days only" is seven
  disjoint intervals.
- A quote must be covered by a single availability window (`covering_window` in
  `services/marketplace_service/services/quotes.py`). Pricing: `daily` charges per started
  24h unit, `nightly` is flat per window, `monthly` is flat for exactly 30 local days.
- `GET /v1/listings/{id}/bookings` is host-only. Drivers currently have no way to see taken time.
- Demo listings come from `scripts/seed_host_demo.py` (8 listings `DEMO-001..008`, 4 hosts,
  3 drivers, ENV=dev only).

## Approaches considered

- **A. Monthly calendar + hour strip.** Rejected by the owner: no hours.
- **B. Day-range only, times in plain fields.** Rejected: no day/night split.
- **C. Calendar without a server "taken" endpoint.** Rejected: shows free on booked dates.
- **Chosen: A, modified by the owner** - calendar with day/night toggle and date-range
  selection, backed by a new privacy-safe availability endpoint and a grouped multi-slot booking.

## Design

### Backend (marketplace-service)

1. **`GET /v1/listings/{id}/calendar?from=YYYY-MM-DD&to=YYYY-MM-DD`** (any signed-in user,
   max 400 days). Returns per date: `{date, day: "free"|"booked"|"closed", night: ..., day_price,
   night_price}`. "booked" = an active booking (held, confirmed, in_use) overlaps the slot;
   "closed" = no availability window covers the slot. No booking data beyond the status.
2. **Slot pricing.** Day slot price = the listing's `daily` window price covering it; night slot
   price = the `nightly` window price. Range total = sum of slot prices. If a `monthly` price
   exists and the range is 30+ days, the cheaper of the two is shown (builder's call on exact
   discount display; must be computed server-side).
3. **Grouped booking.** New `POST /v1/bookings/slot-range` `{listing_id, slot: day|night,
   start_date, end_date}`: re-checks every slot under a lock, creates one booking per slot in a
   single transaction, all sharing a new nullable `booking_group_id` column (Alembic migration).
   All or nothing; any conflict returns 409 with the first taken date. Existing quote/booking
   flows are unchanged.
4. My-bookings and host views show a group as one row ("7 ימים · 9-15/12") where the group id
   is present.

### Frontend (`ListingDetailPage`)

- Replace the "בחירת זמן" panel and `datetime-local` inputs with a `BookingCalendar` component:
  day/night toggle (☀ יום / ☾ לילה), two-month grid (RTL, Sunday first), Airbnb range selection,
  legend (כחול = תפוס, אפור = סגור).
- Blue booked cells: solid brand blue background, white number, `aria-disabled`, not focusable as
  selectable, tooltip "תפוס".
- Sticky price card: dates, count, per-slot price, total, "להזמנה" → confirmation → grouped
  booking request; on 409, refresh calendar and show which date was taken.
- Max selectable range: 365 days; months navigable up to 12 months ahead.

### Demo data (`scripts/seed_host_demo.py`)

- Every demo listing gets day and night availability windows for the next 12 months.
- Random (seeded per listing, so reruns are stable) confirmed bookings by `driver01-03` for the
  next 90 days, ~25-35% of slots, in runs of 1-7 days, day and night independently.
- One fully closed week (no windows, day and night) in next month per listing.
- Idempotent: rerunning replaces only demo-seeded bookings (marked in metadata), never real ones.

## Calls made by me (owner may override)

- Day = 07:00-19:00, night = 19:00-07:00.
- Booked = strong blue; owner-closed = grey struck-out; both unclickable.
- Multi-day bookings are stored as a group of per-slot bookings (needs one migration).
- Demo booking density ~30% over 90 days.

## Left to the builder

Component structure, exact styling within `DESIGN.md`, caching of the calendar endpoint, test
layout (backend tests for the endpoint privacy and all-or-nothing group booking; frontend tests
for unclickable blue cells and range blocking).
