# Database design proposal

Existing tables: `users`, `listings`, `availability_windows`, `quotes`, `bookings`, `payments`. The `bookings_no_overlap` GiST exclusion constraint applies to confirmed and in-use bookings for the same listing and uses half-open timestamp ranges. It does not cover holds, driver overlap, or a 30-day recurring access pattern.

Additive migration sequence:

1. Host verification, rental-right review, terms acceptance, and audit tables. Keep provider references and statuses; avoid raw identity documents in the application database. Add draft/published state separately from existing active/paused semantics, then migrate readers safely.
2. Listing details, private access details in a restricted table, media metadata, and image order. Public approximate coordinates must be distinct from exact entrance coordinates.
3. Base recurring rules, date overrides, owner blocks, and reservation access intervals. Persist UTC `timestamptz` and an IANA timezone. Use `[start_at, end_at)` throughout.
4. Conversation, participants, messages, booking requests, offer versions, request audit, and unread state. Index requests by `(listing_id, created_at, id)` so FIFO is stable.
5. Holds, payment attempts, webhook deduplication, and outbox. Add one protected reservation-interval row for every exact access window, with `driver_id`, `listing_id`, half-open UTC range, status, and hold expiry. Use separate GiST exclusion constraints on `(listing_id, range)` and `(driver_id, range)` for active holds and confirmed/in-use intervals. Both constraints are the final integrity backstop across all mutation paths. Acquire deterministic transaction-scoped locks and recheck availability before insert; a driver lock and query are useful for clear errors but are not sufficient without the driver exclusion constraint. Every booking entry point must write the protected intervals in the same transaction. Do not rely on the existing listing-only constraint for this.
6. Immutable quote/booking commercial snapshots in integer minor units or Decimal. Add review and financial ledger tables after core booking integrity is proven.

For recurring 30-day access, create authoritative protected intervals for every access window within the rental period. A continuous rental protects the full period. Do not collapse recurring access into one whole-month interval or only the first day. Migrations must be additive on existing data and validated against a disposable PostgreSQL database. No historical rows are deleted. PostgreSQL enum values used by historical rows cannot be safely removed on downgrade; test a compatible rollback strategy rather than claiming a destructive enum downgrade.
