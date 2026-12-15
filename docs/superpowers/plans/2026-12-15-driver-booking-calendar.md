# Driver Booking Calendar Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** An Airbnb-style booking calendar on the driver's listing page: pick day or night, pick a date range (1-365 days), booked dates in strong blue and unclickable, grouped all-or-nothing booking, and live-looking demo data.

**Architecture:** marketplace-service gets pure slot helpers, a privacy-safe `GET /v1/listings/{id}/calendar`, and an atomic `POST /v1/bookings/slot-range` that writes one booking per slot sharing a new `booking_group_id`. The frontend replaces the `datetime-local` panel in `ListingDetailPage` with a `BookingCalendar` component. `scripts/seed_host_demo.py` seeds day/night windows, random bookings and a closed week.

**Tech Stack:** FastAPI, SQLAlchemy async, Alembic, Postgres (btree_gist exclusion constraints), pytest; React + TypeScript, Vite, Vitest.

**Spec:** `docs/superpowers/specs/2026-12-15-driver-booking-calendar-design.md`

## Global Constraints

- Work only in `/Users/alon/just4park` on branch `devloper`. No push to `main-1`, no deploy.
- Time zone for slots: `Asia/Jerusalem`. Day slot = 07:00-19:00 local. Night slot = 19:00 local to 07:00 local next day. Slot is identified by the date it starts on.
- Booking statuses that make a slot "booked": `held`, `confirmed`, `in_use` (`ACTIVE_BOOKING_STATUSES` in `quotes.py`).
- Range limits: 1-365 consecutive dates per booking; calendar query max 400 days.
- Calendar response never contains booking ids, driver ids, totals or any personal data.
- UI copy is Hebrew; booked colour is strong brand blue with white text; closed is grey with strike-through; both unclickable.
- Do not use em dashes in any AWS resource name or description.

## Review Focus

1. DST change nights (end of March / end of October): a night slot must still be 19:00-07:00 local, so its UTC length is 11 or 13 hours. Test in Task 1.
2. Two drivers booking overlapping ranges at the same time: exactly one succeeds, the other gets 409, nothing partial is left. Test in Task 4 (sequential race backed by the exclusion constraint).
3. A range whose last date is the day before a booked date must be allowed, and one that includes it must be blocked (off-by-one at range edges). Test in Task 6.
4. A driver who already has an overlapping booking elsewhere must get 409, as in the existing flow. Test in Task 4.
5. Calendar for a paused or non-rentable listing returns every slot `closed`. Test in Task 2.

---

### Task 1: Slot helpers

**Files:**
- Create: `services/marketplace_service/services/slots.py`
- Test: `tests/marketplace_service/test_slots.py`

**Interfaces:**
- Produces:
  - `class Slot(enum.StrEnum): DAY = "day"; NIGHT = "night"`
  - `slot_bounds(day: date, slot: Slot) -> tuple[datetime, datetime]` (UTC-aware)
  - `slot_dates(start: date, end: date) -> list[date]` inclusive; raises `ValueError` if `end < start` or length > 365
  - `range_total(slot_prices: list[Decimal], monthly_price: Decimal | None) -> Decimal`

- [ ] **Step 1: Write failing tests**

```python
def test_day_slot_bounds_local():
    s, e = slot_bounds(date(2027, 1, 10), Slot.DAY)
    assert s.astimezone(JERUSALEM).hour == 7 and e.astimezone(JERUSALEM).hour == 19
    assert e - s == timedelta(hours=12)

def test_night_slot_crosses_midnight():
    s, e = slot_bounds(date(2027, 1, 10), Slot.NIGHT)
    assert s.astimezone(JERUSALEM) == datetime(2027, 1, 10, 19, tzinfo=JERUSALEM)
    assert e.astimezone(JERUSALEM) == datetime(2027, 1, 11, 7, tzinfo=JERUSALEM)

def test_night_slot_on_dst_start_is_11_hours():  # Israel DST starts Fri 2027-03-26 02:00
    s, e = slot_bounds(date(2027, 3, 25), Slot.NIGHT)
    assert e - s == timedelta(hours=11)

def test_slot_dates_inclusive_and_limits():
    assert len(slot_dates(date(2027, 1, 1), date(2027, 1, 7))) == 7
    with pytest.raises(ValueError): slot_dates(date(2027, 1, 2), date(2027, 1, 1))
    with pytest.raises(ValueError): slot_dates(date(2027, 1, 1), date(2028, 1, 1))  # 366

def test_range_total_uses_monthly_when_cheaper():
    assert range_total([Decimal("40")] * 7, Decimal("900")) == Decimal("280.00")
    assert range_total([Decimal("40")] * 31, Decimal("900")) == Decimal("940.00")  # 900 + 1 x 40
    assert range_total([Decimal("40")] * 31, None) == Decimal("1240.00")
```

- [ ] **Step 2: Run** `uv run pytest tests/marketplace_service/test_slots.py -q`. Expected: FAIL, module not found.
- [ ] **Step 3: Implement** `slots.py`. Build local datetimes with `datetime.combine(day, time(7|19), tzinfo=JERUSALEM)` (reuse `JERUSALEM` from `quotes.py`), convert to UTC. `range_total`: `full = n // 30`; total = `min(sum(prices), full * monthly + sum(prices[full*30:]))` when `monthly_price` is set, quantized to cents.
- [ ] **Step 4: Run** the same command. Expected: 5 passed.
- [ ] **Step 5: Commit** `feat(marketplace): day/night slot helpers`

### Task 2: Calendar endpoint

**Files:**
- Modify: `services/shared/schemas/listing.py` (add schemas)
- Create: `services/marketplace_service/services/calendar.py`
- Modify: `services/marketplace_service/routes/listings.py` (route, declared before `/{listing_id}`)
- Test: `tests/marketplace_service/test_calendar.py`

**Interfaces:**
- Consumes: `Slot`, `slot_bounds`, `slot_dates` (Task 1); `covering_window`, `ACTIVE_BOOKING_STATUSES`, `is_rentable` as already used in `bookings.py`.
- Produces:
  - `SlotState = Literal["free", "booked", "closed"]`
  - `CalendarDayOut(BaseModel): date: date; day: SlotState; night: SlotState; day_price: Decimal | None; night_price: Decimal | None`
  - `ListingCalendarOut(BaseModel): listing_id: UUID; monthly_price: Decimal | None; days: list[CalendarDayOut]`
  - `listing_calendar(session, listing_id: UUID, start: date, end: date) -> ListingCalendarOut`
  - `GET /v1/listings/{listing_id}/calendar?from=YYYY-MM-DD&to=YYYY-MM-DD` (any signed-in user)

Rules: a day slot is `free` when a `daily` window covers it and no active booking overlaps; night uses `nightly` windows. Overlapping active booking → `booked` (wins over closed). Otherwise `closed`. Price = the covering window's price, `None` unless free. `monthly_price` = lowest `monthly` window price or `None`. Listing not active or not rentable → all `closed`.

- [ ] **Step 1: Write failing tests** (use existing fixtures `authed_client`, `host_a`, `driver_b`, helpers in `conftest.py`)
  - `test_calendar_marks_free_booked_closed`: daily window on dates D..D+2, nightly window only D, a confirmed booking by another driver on D's day slot → D `{day: booked, night: free}`, D+1 `{day: free, night: closed}`, D+3 `{day: closed, night: closed}`; `day_price` of D+1 equals the window price.
  - `test_calendar_hides_booking_details`: response JSON text contains neither the booking id nor the other driver's id nor the word `total`.
  - `test_calendar_rejects_bad_ranges`: `to < from` → 422; 401-day span → 422.
  - `test_calendar_paused_listing_all_closed`: listing state paused → every slot `closed`.
- [ ] **Step 2: Run** `uv run pytest tests/marketplace_service/test_calendar.py -q`. Expected: FAIL (404 on route).
- [ ] **Step 3: Implement** schemas, `listing_calendar` (one query for windows, one for active bookings overlapping the whole span, then per-slot checks in Python), and the route.
- [ ] **Step 4: Run** test file, then `uv run pytest tests/marketplace_service -q`. Expected: all pass.
- [ ] **Step 5: Commit** `feat(marketplace): privacy-safe listing calendar endpoint`

### Task 3: `booking_group_id` column

**Files:**
- Create: `alembic/versions/c3d4e5f60718_booking_group_id.py` (`down_revision = "b17c0ffee002"`)
- Modify: `services/shared/models/booking.py` (`Booking.booking_group_id: Mapped[uuid.UUID | None]`, indexed)
- Modify: `services/shared/schemas/booking.py` (`BookingOut.booking_group_id: UUID | None = None`)
- Modify: `services/marketplace_service/services/bookings.py` `_to_out` to pass it through
- Test: existing `tests/marketplace_service/test_bookings.py` plus the repo's migration/schema-drift test if present (`grep -rl "alembic" tests | head`)

- [ ] **Step 1:** Write `test_booking_out_has_null_group_by_default` in `test_bookings.py`: an existing-flow booking's JSON has `"booking_group_id": null`.
- [ ] **Step 2: Run** it. Expected: FAIL (key missing).
- [ ] **Step 3: Implement** migration (`op.add_column` nullable UUID + `op.create_index`; downgrade drops both), model, schema, `_to_out`.
- [ ] **Step 4: Run** `uv run alembic upgrade head` against the test DB per repo docs, then `uv run pytest tests/marketplace_service tests -k "migration or schema or bookings" -q`. Expected: pass.
- [ ] **Step 5: Commit** `feat(marketplace): booking_group_id column`

### Task 4: Grouped slot-range booking

**Files:**
- Modify: `services/shared/schemas/booking.py` (`SlotRangeBookingCreate`, `SlotRangeBookingOut`)
- Modify: `services/marketplace_service/services/bookings.py` (`create_slot_range_booking`)
- Modify: `services/marketplace_service/routes/bookings.py` (`POST /v1/bookings/slot-range`, declared before `/{booking_id}` routes)
- Test: `tests/marketplace_service/test_slot_range_booking.py`

**Interfaces:**
- Consumes: Task 1 helpers, Task 2 slot rules (reuse `listing_calendar` internals, not HTTP), Task 3 column.
- Produces:
  - `SlotRangeBookingCreate: listing_id: UUID; slot: Slot; start_date: date; end_date: date; idempotency_key: str`
  - `SlotRangeBookingOut: booking_group_id: UUID; listing_id: UUID; slot: Slot; start_date: date; end_date: date; nights_or_days: int; total: Decimal; bookings: list[BookingOut]`
  - `create_slot_range_booking(session, driver_id: UUID, body: SlotRangeBookingCreate) -> tuple[SlotRangeBookingOut, bool]`

Behaviour: same gate as `create_booking` (ENV `dev` only, else 403). Lock driver (`_lock_driver_booking_changes`) and listing row `FOR UPDATE`. Idempotent replay by `idempotency_key` returns the existing group with `created=False` (HTTP 200). For every date: slot must be `free` per Task 2 rules, driver must have no overlap. First failure: rollback, 409 `CONFLICT` with `detail` containing the ISO date (booked/driver overlap) or 422 `NOT_AVAILABLE` (closed). Success: one `Booking` per slot (`CONFIRMED`, same `booking_group_id`, `idempotency_key=f"{INSTANT_IDEMPOTENCY_PREFIX}{key}:{iso_date}"`), one `Payment` per booking at its slot price, the last slot's payment absorbing any monthly discount so payments sum to `range_total`. `IntegrityError` → `raise_for_integrity_error`.

- [ ] **Step 1: Write failing tests**
  - `test_week_of_days_creates_seven_grouped_bookings`: 201, 7 bookings, one shared group id, totals sum to response `total`, each booking 07:00-19:00 local.
  - `test_range_with_one_booked_date_books_nothing`: another driver holds D+3 day → 409, detail contains D+3 ISO date, zero new bookings in DB.
  - `test_closed_date_in_range_is_422`.
  - `test_driver_overlap_elsewhere_is_409`: driver already booked another listing overlapping D day slot.
  - `test_second_overlapping_range_by_other_driver_fails_cleanly`: driver A books D..D+6, driver B requests D+5..D+8 → 409, B has no bookings.
  - `test_idempotent_retry_returns_200_same_group`.
  - `test_non_dev_env_is_403` (monkeypatch `settings.ENV`).
  - `test_range_over_365_days_is_422`.
- [ ] **Step 2: Run** `uv run pytest tests/marketplace_service/test_slot_range_booking.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** schemas, service, route.
- [ ] **Step 4: Run** file, then `uv run pytest tests/marketplace_service -q`. Expected: all pass.
- [ ] **Step 5: Commit** `feat(marketplace): atomic day/night range booking`

### Task 5: Demo seed (windows, random bookings, closed week)

**Files:**
- Modify: `scripts/seed_host_demo.py`
- Test: `tests/scripts/test_seed_host_demo_calendar.py` (create dir with `__init__.py` if the repo pattern needs it)

**Interfaces:**
- Consumes: `Slot`, `slot_bounds` (Task 1); `booking_group_id` (Task 3).
- Produces:
  - `closed_week(demo_id: str, today: date) -> list[date]` - 7 consecutive dates fully inside next calendar month, chosen by `random.Random(demo_id)`.
  - `demo_booking_runs(demo_id: str, today: date) -> list[tuple[Slot, date, date]]` - runs of 1-7 dates for days 1..90 after today, day and night independent, never touching `closed_week`, target 25-35% of slots, deterministic per `demo_id`.

Seed changes: for listings with a `daily` price, replace windows with one `daily` window per date for the next 365 days (07:00-19:00) and, with a `nightly` price, one `nightly` window per date (19:00-07:00), skipping `closed_week` dates. Keep existing hourly/monthly windows behaviour for listings without daily/nightly prices. Delete bookings (and their payments) whose `idempotency_key` starts with `demo-seed:` for that listing, then insert each run as a group of `CONFIRMED` bookings by `DRIVER_EMAILS[i % 3]`, `idempotency_key=f"demo-seed:{demo_id}:{slot}:{iso_date}"`, with paid payments at the window price. Never touch bookings without that prefix; skip a run if it would overlap a real booking.

- [ ] **Step 1: Write failing tests** (pure functions, no DB)
  - `test_closed_week_is_seven_days_in_next_month`
  - `test_booking_runs_are_deterministic`: same input → same output; different `demo_id` → different output.
  - `test_booking_runs_density_and_bounds`: booked slot share between 0.25 and 0.35; every run length 1-7; all dates in `today+1 .. today+90`; none in `closed_week`.
- [ ] **Step 2: Run** `uv run pytest tests/scripts/test_seed_host_demo_calendar.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** the two functions and the seed changes.
- [ ] **Step 4: Run** the test file. Expected: pass. Then run the seed twice against the local test Postgres (`localhost:5433`, ENV=dev) and check the second run leaves the same booking count.
- [ ] **Step 5: Commit** `feat(demo): calendar windows, random bookings and closed week for demo listings`

### Task 6: `BookingCalendar` component

**Files:**
- Modify: `frontend/src/types/index.ts` (`SlotState`, `CalendarDay`, `ListingCalendar`, `SlotRangeBooking`; `Booking.booking_group_id?: string | null`)
- Modify: `frontend/src/api/services.ts` (`marketplaceApi.listingCalendar(id, from, to)`, `marketplaceApi.bookSlotRange(body)`)
- Create: `frontend/src/components/BookingCalendar.tsx`
- Create: `frontend/src/lib/slotRange.ts`
- Modify: `frontend/src/styles` file the project uses for listing detail (follow `DESIGN.md` tokens)
- Test: `frontend/src/lib/slotRange.test.ts`, `frontend/src/components/BookingCalendar.test.tsx`

**Interfaces:**
- Produces:
  - `type Slot = "day" | "night"`
  - `firstBlockedAfter(days: CalendarDay[], slot: Slot, start: string): string | null`
  - `selectableEnd(days, slot, start, candidate): boolean` (true when `candidate >= start`, span ≤ 365, and no non-free date in `[start, candidate]`)
  - `<BookingCalendar calendar={ListingCalendar} slot={Slot} onSlotChange={(s) => void} value={{start: string | null; end: string | null}} onChange={(v) => void} months={1 | 2} />`

Behaviour: toggle ☀ יום / ☾ לילה; RTL grid, Sunday first, Hebrew month titles; first click sets start, second click sets end (or resets start if before start); after a start is set, dates past `firstBlockedAfter` render disabled; `booked` cells: class `is-booked` (solid blue, white text), `aria-disabled="true"`, title `תפוס`; `closed` cells: class `is-closed` (grey, strike-through), title `סגור`; legend under the grid.

- [ ] **Step 1: Write failing tests**
  - `slotRange.test.ts`: end on the day before a booked date → `true`; end on/after it → `false`; 366-day span → `false`; past start → `false`.
  - `BookingCalendar.test.tsx`: booked cell has `aria-disabled="true"` and clicking it does not call `onChange`; switching to night re-renders night states; selecting start then end calls `onChange` with both ISO dates.
- [ ] **Step 2: Run** `cd frontend && npx vitest run src/lib/slotRange.test.ts src/components/BookingCalendar.test.tsx`. Expected: FAIL.
- [ ] **Step 3: Implement** types, API calls, `slotRange.ts`, component, styles.
- [ ] **Step 4: Run** the same command. Expected: pass.
- [ ] **Step 5: Commit** `feat(frontend): Airbnb-style BookingCalendar component`

### Task 7: Listing page integration and grouped bookings display

**Files:**
- Modify: `frontend/src/pages/ListingDetailPage.tsx` (replace the "בחירת זמן" aside)
- Modify: `frontend/src/pages/MyBookingsPage.tsx` (collapse rows sharing `booking_group_id`)
- Modify: `frontend/src/i18n/he.ts` (new strings)
- Test: `frontend/src/pages/ListingDetailPage.test.tsx`, `frontend/src/pages/MyBookingsPage.test.tsx`

Behaviour: page loads `listingCalendar(id, today, today+364)` with the listing; two months on wide screens, one under 768px. Sticky price card shows dates, count ("7 ימים" / "3 לילות"), per-slot price lines, total (computed with the same rule as `range_total`, labelled "הסכום הסופי מחושב בשרת"), and "להזמנה". Clicking it calls `bookSlotRange` with a fresh idempotency key; success links to `/bookings`; 409 reloads the calendar and shows "התאריך {date} נתפס בינתיים. בחר טווח אחר."; 422 shows the server message. My-bookings shows one row per group: listing, "{n} ימים|לילות · {first}-{last}", summed total.

- [ ] **Step 1: Write failing tests**
  - ListingDetailPage: renders calendar from mocked API; selecting a 3-day range shows "3 ימים" and the summed total; a mocked 409 shows the conflict message and refetches the calendar.
  - MyBookingsPage: three bookings with one group id render as one row with "3 ימים".
- [ ] **Step 2: Run** `cd frontend && npx vitest run src/pages/ListingDetailPage.test.tsx src/pages/MyBookingsPage.test.tsx`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `cd frontend && npm test` and `npx tsc --noEmit`. Expected: all pass, no type errors.
- [ ] **Step 5: Commit** `feat(frontend): driver booking calendar on listing page`

### Task 8: Apply to the dev environment and verify

- [ ] **Step 1:** `uv run pytest -q` (full backend) and `cd frontend && npm test`. Expected: all pass.
- [ ] **Step 2:** Rebuild/restart `marketplace-service` and `frontend` containers in this compose project only (`docker compose up -d --build marketplace-service frontend`).
- [ ] **Step 3:** Apply the migration and run `scripts/seed_host_demo.py` against the configured dev database (RDS `just4park-dev`, ENV=dev) using the project's documented commands. Report the counts it prints.
- [ ] **Step 4:** Sign in as `driver01@just4park.test`, open a demo listing, and check in the browser: blue booked dates, grey closed week next month, day/night toggle, a range booking succeeding, and a range across a blue date blocked. Screenshot for the owner.
- [ ] **Step 5:** Commit any fixes; push `devloper` only after the owner confirms.
