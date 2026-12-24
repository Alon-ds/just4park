# Database Audit

Evidence: local Postgres 16 + pgvector, Alembic run in this audit (VERIFIED): `upgrade head` -> `downgrade base` -> `upgrade head` all succeed; `alembic check` reports "No new upgrade operations detected" (models == migrations); single head `b8d7e4f90123`; 11 revisions. CI also runs a migration drift step.

| ID | Item | Finding | Sev | Status |
|---|---|---|---|---|
| DB-01 | Monetary types | `Listing.price`, `Quote.total`, `Payment.amount` are `Numeric(10,2)`. Public lot tariffs (`tariff_day/night/daily`) are `Float` and `lat/lon/confidence` are Float (acceptable for coordinates). Tariffs are informational comparisons; the pricing engine (PR #52/#53) must convert via Decimal before any billing statement. | P2 | OPEN |
| DB-02 | Timezones | All timestamp columns use `DateTime(timezone=True)` (timestamptz), `datetime.now(UTC)` in services. UTC storage confirmed by reading models. | - | VERIFIED (READ) |
| DB-03 | Concurrency | Booking overlap prevented by exclusion constraint; listing row `FOR UPDATE` serialises; idempotency unique constraint; gate counter updated in one SQL statement with `LEAST/GREATEST`. Concurrency tests exist (`asyncio.gather` in `tests/marketplace_service/test_bookings.py`, integration flow). | - | VERIFIED (tests pass) |
| DB-04 | Isolation level | Default READ COMMITTED; no `SERIALIZABLE` use. Safe given row locks + constraints. | P3 | accepted |
| DB-05 | FK delete policy | Only one `ondelete` (`SET NULL` on gate operator). No FK declares CASCADE/RESTRICT intent; no user-deletion/GDPR erasure flow exists, so deleting a user with bookings/appeals would fail on FK. | P2 | OPEN |
| DB-06 | Snapshot retention | `prune_old_snapshots` and `scripts/prune_occupancy_snapshots.py` + systemd timer exist. Not scheduled in docker-compose or a cloud scheduler. | P2 | OPEN (cloud) |
| DB-07 | Indexes | Appeal `purge_after` indexed; ~30 index/constraint declarations. EXPLAIN plans under realistic volume **NOT VERIFIED**. | P3 | NOT VERIFIED |
| DB-08 | Rollback safety | Round trip verified on an empty DB. Downgrade on populated data **NOT VERIFIED**; the pgvector extension is created, never dropped (fine). | P3 | NOT VERIFIED |
| DB-09 | Connection pooling | One engine per service process; pool sizing/RDS `max_connections` budget for 6 services not documented. | P2 | OPEN |
| DB-10 | pgvector on managed DB | RDS/Aurora support pgvector, but `CREATE EXTENSION` runs in migrations; the migration role needs rds_superuser. | P2 | OPEN |
