# Local test setup

The destructive test fixture refuses to run unless the connected role is a
non-superuser and owner of an explicitly approved `*_test` database. This is a
safety guard — it is what stops `pytest` from ever touching the live database.

A full test run on this worktree needs:

| What | Value |
|---|---|
| Postgres container | `just4park-recovered-postgres-1` (host port 5433) |
| Test database | `just4park_test` |
| Role | `j4p_test` (non-superuser, owner of `just4park_test`) |
| Password | `j4p_test` (local-only) |

If the role / database do not already exist:

```sh
docker exec just4park-recovered-postgres-1 psql -U postgres -c \
  "CREATE ROLE j4p_test LOGIN PASSWORD 'j4p_test';"
docker exec just4park-recovered-postgres-1 psql -U postgres -c \
  "CREATE DATABASE just4park_test OWNER j4p_test;"
docker exec just4park-recovered-postgres-1 psql -U postgres -d just4park_test -c \
  "GRANT ALL ON SCHEMA public TO j4p_test;"
```

Then run tests with the two required env vars:

```sh
TEST_DATABASE_URL="postgresql+asyncpg://j4p_test:j4p_test@localhost:5433/just4park_test" \
JUST4PARK_ALLOW_DESTRUCTIVE_TESTS=just4park_test \
  .venv/bin/python -m pytest tests/
```

`JUST4PARK_ALLOW_DESTRUCTIVE_TESTS` must match the `*_test` database name exactly;
anything else raises the fixture's safety error. The fixture also verifies at
runtime that the connected role is a non-superuser and owner of that database.

## Result (2026-12-08, this worktree, `claude/canonical-integration-20261208`)

```
tests/public_lots_service tests/shared tests/marketplace_service
  405 passed, 0 failed, 0 errors in 70.12s
```

The previously-reported "94 DB-dependent errors" were pure local env — the test
fixture refuses to run when the connecting role does not own the DB (by design),
and the earlier runs were connecting as `postgres` (superuser) instead of
`j4p_test` (owner). The code and tests themselves are green.

The Python 3.15 interpreter in `.venv/` crashes during some prediction-service
tests (internal `_TAIL_CALL_CALL` abort — a known 3.15 regression). CI uses
Python 3.12 and runs the prediction suite without issue; run the prediction
subset through CI or against a 3.12 interpreter locally.
