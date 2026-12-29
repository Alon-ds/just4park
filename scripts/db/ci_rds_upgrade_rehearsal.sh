#!/usr/bin/env bash
# CI-only: replay the RDS upgrade path f5a601b2c3d4 -> head on the isolated test
# database with representative data, and prove the compatibility check catches
# the pre-upgrade schema and accepts the upgraded one without losing rows.
set -euo pipefail
: "${CI:?CI only}"
[[ "${JUST4PARK_DATABASE_CLASS:-}" == "ci" ]] || { echo "requires JUST4PARK_DATABASE_CLASS=ci"; exit 1; }
PSQL=(psql "${PSQL_URL:?set PSQL_URL to the libpq URL of the CI test DB}" -v ON_ERROR_STOP=1 -qtA)

# Runs first, on the fresh CI database (extensions are created by the job).
[[ -z "$("${PSQL[@]}" -c "SELECT to_regclass('public.alembic_version')")" ]] \
  || { echo "rehearsal requires a fresh database"; exit 1; }
alembic upgrade f5a601b2c3d4

"${PSQL[@]}" <<'SQL'
INSERT INTO users (id, email, google_sub) VALUES
  ('00000000-0000-0000-0000-0000000000a1', 'host@ci.test', 'ci-host'),
  ('00000000-0000-0000-0000-0000000000a2', 'driver@ci.test', 'ci-driver');
INSERT INTO listings (id, host_id, lat, lon, city, access_type, state) VALUES
  ('00000000-0000-0000-0000-0000000000b1', '00000000-0000-0000-0000-0000000000a1',
   32.08, 34.78, 'Tel Aviv', 'gate', 'active');
INSERT INTO bookings (id, listing_id, driver_id, start_at, end_at, status, idempotency_key, created_at) VALUES
  ('d1c4ac1e-ada6-4dbc-8b4f-c668c45c714d', '00000000-0000-0000-0000-0000000000b1',
   '00000000-0000-0000-0000-0000000000a2', '2026-11-01 08:00+00', '2026-11-01 10:00+00',
   'confirmed', 'ci-historical', '2026-11-20 00:00+00'),
  ('00000000-0000-0000-0000-0000000000c1', '00000000-0000-0000-0000-0000000000b1',
   '00000000-0000-0000-0000-0000000000a2', '2026-11-02 08:00+00', '2026-11-02 10:00+00',
   'confirmed', 'ci-regular', '2026-11-21 00:00+00');
SQL

if python -m scripts.db.check_schema_compatibility; then
  echo "FAIL: compatibility check accepted the pre-upgrade schema"; exit 1
fi

alembic upgrade head
python -m scripts.db.check_schema_compatibility

"${PSQL[@]}" <<'SQL'
DO $$
BEGIN
  IF (SELECT count(*) FROM users) <> 2 OR (SELECT count(*) FROM listings) <> 1
     OR (SELECT count(*) FROM bookings) <> 2 THEN
    RAISE EXCEPTION 'rows lost during upgrade';
  END IF;
  IF (SELECT created_at FROM bookings WHERE id = '00000000-0000-0000-0000-0000000000c1')
     <> '2026-11-21 00:00+00' THEN
    RAISE EXCEPTION 'unrelated booking timestamp changed';
  END IF;
  IF (SELECT created_at FROM bookings WHERE id = 'd1c4ac1e-ada6-4dbc-8b4f-c668c45c714d') IS NOT NULL
     OR (SELECT count(*) FROM _b16_booking_created_at_rollback) <> 1 THEN
    RAISE EXCEPTION 'historical timestamp correction not recorded';
  END IF;
  IF (SELECT count(*) FROM bookings WHERE booking_group_id IS NOT NULL) <> 0 THEN
    RAISE EXCEPTION 'booking_group_id backfilled unexpectedly';
  END IF;
END $$;
SQL
echo "RDS upgrade rehearsal passed"
