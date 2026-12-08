# Appeals database and migration audit

Date: 2026-12-08. Static source review only; no live DB query or migration was run.

## Schema inventory

- `appeals`: user ownership FK, state enum, ticket identity, JSONB extraction fields and answers, submission idempotency key, autofill/submission metadata; partial unique index on active `(user_id, authority, ticket_number)`.
- `appeal_documents`: appeal FK, declared type/size/hash, encrypted bytes, upload/purge/deletion timestamps; indexes on appeal, purge time.
- `appeal_drafts`: appeal FK, version, text hash, citations JSONB, approval timestamp; unique `(appeal_id, version)`.
- Migration `d4e5f6a7b8c9` creates these tables. Static `alembic heads` reports one head: `b7c9d1e4f602`.

## Safety and gaps

Ownership is enforced in service layer before access. The active-ticket and draft-version DB constraints provide useful concurrency protection. No migration containing duplicate `user_corrections` was found in the inspected migration list, but no full historical-branch comparison or live catalog inspection was performed. Foreign keys do not specify cascade behavior. No pgvector dependency appears in Appeals tables.

No fresh-install/upgrade/downgrade, persisted restart, rollback, cross-user DB isolation, duplicate race, or live schema drift test was run in this pass. Existing test fixtures use shared repository test configuration; confirm their DB is disposable before running broader tests. Never run migrations against the current shared runtime until identity and backup are verified.
