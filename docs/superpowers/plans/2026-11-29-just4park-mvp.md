# Just4Park MVP Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a working parking search and booking platform for Tel Aviv with 4 HTTP services, real GIS data, and an AI assistant — deployable to EC2 with CI/CD.

**Architecture:** Monorepo with 4 FastAPI services sharing one PostgreSQL+pgvector instance. Services communicate over HTTP. Docker Compose for local dev, systemd+nginx on EC2. React frontend via Vite.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy 2.0, Alembic, React 18 (TypeScript, Vite), PostgreSQL 16+pgvector, Google OAuth 2.0, LangGraph, Claude claude-sonnet-5-5, Langfuse, GitHub Actions, AWS EC2.

**Spec:** `docs/superpowers/specs/2026-11-29-just4park-mvp-design.md` and `docs/spec.md`

## Global Constraints

- Python 3.12+, FastAPI 0.110+, SQLAlchemy 2.0 (async), Pydantic v2.
- All timestamps stored as UTC `datetime`, displayed in `Asia/Jerusalem`.
- City is a first-class field on every location entity (default: `tel_aviv`).
- Structured JSON error responses: `{"error": {"code": str, "message": str, "details": dict | null}}`.
- Every service endpoint requires JWT auth except `GET /health` and the OAuth callback.
- No secrets in code — all via environment variables.
- Reservations use half-open intervals `[start, end)`.
- English code, Hebrew UI strings.

## Review Focus

1. **Stale GIS data displayed as fresh:** A snapshot older than 10 minutes must show `not_current: true`; the UI must label it. Test: insert a snapshot with `fetched_at` 11 min ago, assert the search response marks it stale.
2. **Overlapping bookings on the same listing:** Two concurrent booking requests for overlapping dates must result in exactly one `confirmed` booking and one `409`. Test: two threads call create-booking simultaneously with overlapping windows.
3. **Host editing another host's listing:** `PUT /v1/listings/{id}` with a valid JWT for a different host must return 403, not 404. Test: create listing as host A, attempt edit as host B.
4. **AI inventing availability:** The agent must never claim a lot is available without a tool result backing it. Test: golden eval case where no tool returns availability; assert response says "unknown" or "no data".
5. **Expired quote used for booking:** `POST /v1/bookings` with a `quote_id` whose `expires_at` is in the past must return 410. Test: create quote, advance clock past expiry, attempt booking.

---

## File Structure

```
just4park/
├── .github/workflows/
│   ├── ci.yml
│   └── cd.yml
├── docker-compose.yml
├── pyproject.toml                    # root: shared deps, linting, pytest config
├── alembic.ini
├── alembic/
│   └── versions/                     # migration files
├── services/
│   ├── shared/
│   │   ├── config.py                 # Settings from env vars (pydantic-settings)
│   │   ├── database.py               # async engine, session factory
│   │   ├── auth.py                   # JWT creation + verification, get_current_user dependency
│   │   ├── errors.py                 # structured error classes + FastAPI exception handlers
│   │   ├── models/
│   │   │   ├── user.py               # User, Routine, Trip
│   │   │   ├── public_lot.py         # PublicLot, OccupancySnapshot, LotStat
│   │   │   ├── listing.py            # Listing, AvailabilityWindow
│   │   │   └── booking.py            # Quote, Booking, Payment, ParkingOutcome
│   │   └── schemas/
│   │       ├── user.py               # Pydantic: UserOut, RoutineCreate, RoutineOut
│   │       ├── public_lot.py         # LotOut, LotSearchParams, LotSearchResult
│   │       ├── listing.py            # ListingCreate, ListingOut, AvailabilityWindowCreate
│   │       ├── booking.py            # QuoteRequest, QuoteOut, BookingCreate, BookingOut
│   │       └── search.py             # UnifiedSearchParams, UnifiedSearchResult, RankedOption
│   ├── user_service/
│   │   ├── main.py                   # FastAPI app, mount routes
│   │   ├── routes/
│   │   │   ├── auth.py               # GET /auth/google, GET /auth/google/callback, GET /auth/me
│   │   │   └── routines.py           # CRUD /v1/routines
│   │   └── services/
│   │       ├── oauth.py              # Google OAuth token exchange
│   │       └── routines.py           # routine CRUD logic
│   ├── public_lots_service/
│   │   ├── main.py
│   │   ├── routes/
│   │   │   └── lots.py               # GET /v1/lots/search, GET /v1/lots/{id}
│   │   └── services/
│   │       ├── gis_client.py         # fetch TLV GIS layer 970
│   │       ├── occupancy_provider.py # live → forecast → seeded fallback chain
│   │       ├── ranking.py            # deterministic scoring: S = 0.35A + 0.25(1-P) + 0.25(1-D) + 0.15F
│   │       └── ingestion.py          # SQS consumer / direct poll endpoint for GIS data
│   ├── marketplace_service/
│   │   ├── main.py
│   │   ├── routes/
│   │   │   ├── listings.py           # CRUD /v1/listings, GET /v1/listings/search
│   │   │   └── bookings.py           # POST /v1/quotes, POST /v1/bookings, POST /v1/bookings/{id}/cancel
│   │   └── services/
│   │       ├── listings.py           # listing CRUD + ownership checks
│   │       ├── quotes.py             # price calculation + quote creation with TTL
│   │       └── bookings.py           # atomic booking with overlap prevention, mock payment
│   └── ai_service/
│       ├── main.py
│       ├── routes/
│       │   └── assistant.py          # POST /v1/assistant/query
│       ├── agent/
│       │   ├── graph.py              # LangGraph flow: intent → tools → ranking → response
│       │   ├── tools.py              # search_parking, get_tariff_rules, get_routine, get_quote, create_hold
│       │   └── prompts.py            # system prompt + tool descriptions in Hebrew
│       └── rag/
│           ├── indexer.py            # chunk + embed tariff docs into pgvector
│           └── retriever.py          # similarity search for RAG context
├── frontend/
│   ├── package.json
│   ├── vite.config.ts
│   ├── index.html
│   └── src/
│       ├── main.tsx
│       ├── App.tsx
│       ├── api/
│       │   └── client.ts             # axios instance with JWT interceptor
│       ├── auth/
│       │   ├── AuthProvider.tsx       # Google OAuth context + JWT storage
│       │   └── ProtectedRoute.tsx
│       ├── pages/
│       │   ├── SearchPage.tsx         # map + search + results
│       │   ├── BookingPage.tsx        # quote → confirm → navigation
│       │   ├── HostPage.tsx           # listing management
│       │   └── ChatPage.tsx           # AI assistant
│       ├── components/
│       │   ├── Map.tsx                # Google Maps wrapper
│       │   ├── LotCard.tsx            # public lot card with status badge
│       │   ├── ListingCard.tsx        # private listing card
│       │   └── ChatWindow.tsx         # chat message list + input
│       └── types/
│           └── index.ts              # TypeScript types matching backend schemas
├── tests/
│   ├── conftest.py                   # test DB, async client, fixtures
│   ├── user_service/
│   │   ├── test_auth.py
│   │   └── test_routines.py
│   ├── public_lots_service/
│   │   ├── test_gis_client.py
│   │   ├── test_occupancy_provider.py
│   │   ├── test_ranking.py
│   │   └── test_lots_search.py
│   ├── marketplace_service/
│   │   ├── test_listings.py
│   │   ├── test_quotes.py
│   │   └── test_bookings.py
│   ├── ai_service/
│   │   ├── test_tool_routing.py
│   │   └── test_rag.py
│   └── integration/
│       └── test_search_book_flow.py
├── scripts/
│   ├── seed_lots.py                  # seed public lots from GIS for dev
│   └── seed_demo.py                  # seed demo data: users, listings, bookings, history
└── docs/
```

---

### Task 1: Repo Scaffold, Shared Models, and Database

**Files:**
- Create: `pyproject.toml`, `alembic.ini`, `alembic/env.py`, `docker-compose.yml`, `services/shared/config.py`, `services/shared/database.py`, `services/shared/errors.py`, `services/shared/models/user.py`, `services/shared/models/public_lot.py`, `services/shared/models/listing.py`, `services/shared/models/booking.py`
- Create: `tests/conftest.py`

**Interfaces:**
- Consumes: nothing (first task)
- Produces:
  - `services.shared.database.get_session() -> AsyncGenerator[AsyncSession]` (FastAPI dependency)
  - `services.shared.database.engine: AsyncEngine`
  - `services.shared.config.Settings` (pydantic-settings with `DATABASE_URL`, `JWT_SECRET`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `ANTHROPIC_API_KEY`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`)
  - `services.shared.errors.AppError(code: str, message: str, status: int, details: dict | None)` + `register_error_handlers(app: FastAPI)`
  - SQLAlchemy models: `User`, `Routine`, `Trip`, `PublicLot`, `OccupancySnapshot`, `LotStat`, `Listing`, `AvailabilityWindow`, `Quote`, `Booking`, `Payment`, `ParkingOutcome`
  - `tests.conftest`: `db_session` fixture (async, uses test DB), `async_client` fixture factory

- [ ] **Step 1: Create `pyproject.toml` with project dependencies**

Dependencies: `fastapi`, `uvicorn[standard]`, `sqlalchemy[asyncio]`, `asyncpg`, `alembic`, `pydantic-settings`, `python-jose[cryptography]`, `httpx`, `pgvector`. Dev: `pytest`, `pytest-asyncio`, `ruff`, `mypy`.

- [ ] **Step 2: Create `docker-compose.yml`**

Services: `postgres` (image postgres:16, port 5432, with pgvector extension init script), `user-service`, `public-lots-service`, `marketplace-service`, `ai-service` (each building from repo root with a service-specific CMD). Shared `.env` file for secrets.

- [ ] **Step 3: Write test for database session lifecycle**

```python
# tests/test_database.py
async def test_session_creates_and_rolls_back(db_session):
    # Insert a row, verify it exists in session, session rollback cleans up
    ...
```

- [ ] **Step 4: Implement `services/shared/config.py` and `services/shared/database.py`**

`Settings` reads from env with defaults for local dev. `database.py` exports `engine`, `Base` (DeclarativeBase), and `get_session` async generator.

- [ ] **Step 5: Implement all SQLAlchemy models**

One file per domain. Key details from spec:
- `User`: `id` UUID PK, `email` unique, `google_sub` unique, `roles` ARRAY(String) default `["driver"]`, `routine_consent` bool default false
- `PublicLot`: `id` string PK (from GIS), `source_id`, `name`, `location` (lat/lon as two float columns), `status` enum (`AVAILABLE`, `LIMITED`, `FULL`, `CLOSED`, `UNKNOWN`), `city` default `tel_aviv`
- `OccupancySnapshot`: `lot_id` FK, `observed_at`, `fetched_at`, `status`, `confidence` float, `source` string
- `Listing`: `id` UUID, `host_id` FK→User, `location` lat/lon, `city`, `access_type`, `state` enum (`active`, `paused`), `vehicle_limits` JSON, `parking_right_type`, `rental_eligibility`
- `AvailabilityWindow`: `listing_id` FK, `start_at` datetime(UTC), `end_at` datetime(UTC), `package_type` enum (`hourly`, `daily`, `nightly`), `price` Numeric
- `Quote`: `listing_id` FK, `start_at`, `end_at`, `total` Numeric, `expires_at`, `rate_version`
- `Booking`: `listing_id` FK, `driver_id` FK→User, `start_at`, `end_at`, `status` enum (`quoted`, `held`, `confirmed`, `in_use`, `completed`, `cancelled`, `disputed`), `idempotency_key` unique

- [ ] **Step 6: Run test to verify model creation works**

Run: `pytest tests/test_database.py -v`

- [ ] **Step 7: Set up Alembic and generate initial migration**

```bash
alembic init alembic
# Edit env.py to use shared.database.Base.metadata and async engine
alembic revision --autogenerate -m "initial schema"
alembic upgrade head
```

- [ ] **Step 8: Implement `services/shared/errors.py`**

`AppError(code, message, status, details)` exception class. `register_error_handlers(app)` adds handler returning `{"error": {"code": ..., "message": ..., "details": ...}}`. Standard codes: `NOT_FOUND`, `FORBIDDEN`, `CONFLICT`, `VALIDATION`, `EXPIRED`, `INTERNAL`.

- [ ] **Step 9: Write `tests/conftest.py` with shared fixtures**

`db_session`: creates tables in test DB (SQLite async or test Postgres), yields session, drops tables. `async_client(app)`: factory returning `httpx.AsyncClient` mounted on a FastAPI app.

- [ ] **Step 10: Verify all tests pass, commit**

```bash
pytest tests/ -v
git add -A
git commit -m "feat: repo scaffold, shared models, database, and error handling"
```

---

### Task 2: CI Pipeline

**Files:**
- Create: `.github/workflows/ci.yml`

**Interfaces:**
- Consumes: `pyproject.toml` (task 1)
- Produces: GitHub Actions workflow that runs on every PR to `main`

- [ ] **Step 1: Create `.github/workflows/ci.yml`**

Triggers: `pull_request` to `main`. Jobs:
1. `lint`: `ruff check .`
2. `test`: start Postgres service container (with pgvector), run `pytest --tb=short -q`
3. `typecheck`: `mypy services/ --ignore-missing-imports`

Use `services.postgres` with `image: pgvector/pgvector:pg16`.

- [ ] **Step 2: Verify CI config is valid YAML**

```bash
python -c "import yaml; yaml.safe_load(open('.github/workflows/ci.yml'))"
```

- [ ] **Step 3: Commit and push to a branch to test CI**

```bash
git checkout -b feat/ci-pipeline
git add .github/
git commit -m "ci: add lint, test, and typecheck pipeline"
git push origin feat/ci-pipeline
```

---

### Task 3: Auth — user-service with Google OAuth + JWT

**Files:**
- Create: `services/shared/auth.py`, `services/shared/schemas/user.py`, `services/user_service/main.py`, `services/user_service/routes/auth.py`, `services/user_service/routes/routines.py`, `services/user_service/services/oauth.py`, `services/user_service/services/routines.py`
- Test: `tests/user_service/test_auth.py`, `tests/user_service/test_routines.py`

**Interfaces:**
- Consumes: `get_session`, `Settings`, `User`, `Routine` models, `AppError` (task 1)
- Produces:
  - `services.shared.auth.create_jwt(user_id: UUID, roles: list[str]) -> str`
  - `services.shared.auth.get_current_user(token: str, session: AsyncSession) -> User` (FastAPI `Depends`)
  - `services.shared.auth.require_role(role: str) -> Callable` (FastAPI dependency factory)
  - Endpoints: `GET /auth/google` → redirect, `GET /auth/google/callback` → JWT, `GET /auth/me` → UserOut
  - Endpoints: `GET /v1/routines`, `POST /v1/routines`, `PUT /v1/routines/{id}`, `DELETE /v1/routines/{id}`
  - Pydantic: `UserOut(id, email, roles)`, `RoutineCreate(destination_lat, destination_lon, day_of_week, departure_time)`, `RoutineOut(id, user_id, ...)`

- [ ] **Step 1: Write failing test for JWT creation and verification**

```python
# tests/user_service/test_auth.py
def test_create_and_verify_jwt():
    token = create_jwt(user_id=uuid4(), roles=["driver"])
    payload = verify_jwt(token)
    assert payload["roles"] == ["driver"]


def test_expired_jwt_raises():
    token = create_jwt(user_id=uuid4(), roles=["driver"], expires_delta=timedelta(seconds=-1))
    with pytest.raises(AppError) as exc:
        verify_jwt(token)
    assert exc.value.code == "TOKEN_EXPIRED"
```

- [ ] **Step 2: Run tests, verify they fail**

- [ ] **Step 3: Implement `services/shared/auth.py`**

`create_jwt(user_id, roles, expires_delta=timedelta(hours=24)) -> str` using `python-jose`. `verify_jwt(token) -> dict` raises `AppError("TOKEN_EXPIRED", status=401)` or `AppError("TOKEN_INVALID", status=401)`. `get_current_user` FastAPI dependency extracts Bearer token, verifies, loads User from DB. `require_role(role)` returns a dependency that checks `role in user.roles`.

- [ ] **Step 4: Run tests, verify they pass**

- [ ] **Step 5: Write failing test for OAuth callback (mocked Google)**

```python
# tests/user_service/test_auth.py
async def test_google_callback_creates_user(async_client, db_session, monkeypatch):
    monkeypatch.setattr(
        "services.user_service.services.oauth.exchange_code",
        AsyncMock(return_value={"sub": "g123", "email": "test@gmail.com"}),
    )
    resp = await async_client.get("/auth/google/callback?code=fake")
    assert resp.status_code == 200
    assert "access_token" in resp.json()
    # Verify user created in DB
    user = await db_session.execute(select(User).where(User.google_sub == "g123"))
    assert user.scalar_one().email == "test@gmail.com"
```

- [ ] **Step 6: Implement OAuth routes and service**

`services/user_service/services/oauth.py`: `exchange_code(code: str) -> dict` calls Google token + userinfo endpoints. `services/user_service/routes/auth.py`: `GET /auth/google` redirects to Google consent URL, `GET /auth/google/callback` exchanges code, upserts user (insert or update on `google_sub`), returns JWT. `GET /auth/me` returns `UserOut` for current user.

- [ ] **Step 7: Run tests, verify they pass**

- [ ] **Step 8: Write failing test for routine CRUD**

```python
# tests/user_service/test_routines.py
async def test_create_routine(authed_client, db_session):
    resp = await authed_client.post(
        "/v1/routines",
        json={
            "destination_lat": 32.0853,
            "destination_lon": 34.7818,
            "day_of_week": 0,
            "departure_time": "08:30",
        },
    )
    assert resp.status_code == 201
    assert resp.json()["day_of_week"] == 0


async def test_delete_other_users_routine_forbidden(authed_client_b, routine_of_a):
    resp = await authed_client_b.delete(f"/v1/routines/{routine_of_a.id}")
    assert resp.status_code == 403
```

- [ ] **Step 9: Implement routine CRUD routes and service**

Standard CRUD with ownership checks. User can only read/write their own routines.

- [ ] **Step 10: Implement user-service `main.py`**

Mount auth and routine routers. Register error handlers. Add `/health` endpoint.

- [ ] **Step 11: Run all user-service tests, commit**

```bash
pytest tests/user_service/ -v
git add -A
git commit -m "feat: user-service with Google OAuth, JWT auth, and routine CRUD"
```

---

### Task 4: Public Lots — GIS Ingestion, Search, and Ranking

**Files:**
- Create: `services/shared/schemas/public_lot.py`, `services/shared/schemas/search.py`, `services/public_lots_service/main.py`, `services/public_lots_service/routes/lots.py`, `services/public_lots_service/services/gis_client.py`, `services/public_lots_service/services/occupancy_provider.py`, `services/public_lots_service/services/ranking.py`, `services/public_lots_service/services/ingestion.py`, `scripts/seed_lots.py`
- Test: `tests/public_lots_service/test_gis_client.py`, `tests/public_lots_service/test_occupancy_provider.py`, `tests/public_lots_service/test_ranking.py`, `tests/public_lots_service/test_lots_search.py`

**Interfaces:**
- Consumes: `get_session`, `Settings`, `PublicLot`, `OccupancySnapshot`, `LotStat` models (task 1); `get_current_user` (task 3)
- Produces:
  - `services.public_lots_service.services.gis_client.fetch_layer_970() -> list[GISLotRaw]` (dataclass with lot_id, name, lat, lon, status, tariff_day, tariff_night)
  - `services.public_lots_service.services.occupancy_provider.get_occupancy(lot_id: str, at: datetime) -> OccupancyReading(status, confidence, source, is_stale)` — tries live → forecast → seeded
  - `services.public_lots_service.services.ranking.score(option: RankedOption) -> float` — `S = 0.35*A + 0.25*(1-P) + 0.25*(1-D) + 0.15*F`
  - Endpoints: `GET /v1/lots/search?lat=&lon=&radius_m=&city=` → `LotSearchResult`, `GET /v1/lots/{id}` → `LotOut`
  - `POST /v1/lots/ingest` (internal, called by Lambda/SQS or cron) → triggers GIS fetch and DB upsert
  - Pydantic: `LotOut(id, name, lat, lon, status, source, freshness_minutes, is_stale, tariff_day, tariff_night, confidence)`, `LotSearchResult(lots: list[LotOut], partial_error: str | None)`

- [ ] **Step 1: Write failing test for GIS client (mocked HTTP)**

```python
# tests/public_lots_service/test_gis_client.py
async def test_fetch_layer_970_parses_features(mock_gis_response):
    lots = await fetch_layer_970()
    assert len(lots) == 2  # fixture has 2 features
    assert lots[0].name == "Dizengoff Center"
    assert lots[0].status == "AVAILABLE"


async def test_fetch_layer_970_handles_timeout(mock_gis_timeout):
    lots = await fetch_layer_970()
    assert lots == []  # graceful degradation
```

- [ ] **Step 2: Implement `gis_client.py`**

`fetch_layer_970()`: HTTP GET to `https://gis.tel-aviv.gov.il/arcgis/rest/services/...` with `f=json`. Parse `features` array. Map Hebrew status strings to enum. Return empty list on timeout/error (no crash).

- [ ] **Step 3: Run tests, verify they pass**

- [ ] **Step 4: Write failing test for occupancy provider fallback chain**

```python
# tests/public_lots_service/test_occupancy_provider.py
async def test_live_reading_used_when_fresh(db_session):
    # Insert snapshot 5 min ago
    reading = await get_occupancy("lot1", datetime.utcnow())
    assert reading.source == "live"
    assert reading.is_stale == False


async def test_stale_reading_flagged(db_session):
    # Insert snapshot 11 min ago
    reading = await get_occupancy("lot1", datetime.utcnow())
    assert reading.is_stale == True


async def test_forecast_used_when_no_live(db_session):
    # Insert LotStat but no recent snapshot
    reading = await get_occupancy("lot1", datetime.utcnow())
    assert reading.source == "forecast"
    assert reading.confidence < 1.0
```

- [ ] **Step 5: Implement `occupancy_provider.py`**

`get_occupancy(lot_id, at)`: query latest `OccupancySnapshot` where `fetched_at > now - 10min`. If found and fresh → return live. If found and stale → return with `is_stale=True`. If not found → query `LotStat` for `day_of_week` + `hour` → return forecast. If nothing → return `UNKNOWN` with confidence 0.

- [ ] **Step 6: Run tests, verify they pass**

- [ ] **Step 7: Write failing test for ranking**

```python
# tests/public_lots_service/test_ranking.py
def test_ranking_formula():
    opt = RankedOption(availability=0.9, price_norm=0.3, distance_norm=0.2, preference_fit=0.5)
    assert score(opt) == pytest.approx(0.35 * 0.9 + 0.25 * 0.7 + 0.25 * 0.8 + 0.15 * 0.5, abs=0.001)


def test_ranking_tiebreak_by_freshness():
    a = RankedOption(
        availability=0.5,
        price_norm=0.5,
        distance_norm=0.5,
        preference_fit=0.5,
        freshness_minutes=2,
        distance_m=500,
        lot_id="aaa",
    )
    b = RankedOption(
        availability=0.5,
        price_norm=0.5,
        distance_norm=0.5,
        preference_fit=0.5,
        freshness_minutes=5,
        distance_m=500,
        lot_id="bbb",
    )
    ranked = rank([a, b])
    assert ranked[0].lot_id == "aaa"  # fresher wins
```

- [ ] **Step 8: Implement `ranking.py`**

`score(option: RankedOption) -> float` with the formula. `rank(options: list[RankedOption]) -> list[RankedOption]` sorts by score desc, then freshness asc, distance asc, lot_id asc.

- [ ] **Step 9: Run tests, verify they pass**

- [ ] **Step 10: Write failing test for lots search endpoint**

```python
# tests/public_lots_service/test_lots_search.py
async def test_search_returns_lots_within_radius(authed_client, seeded_lots):
    resp = await authed_client.get(
        "/v1/lots/search", params={"lat": 32.0853, "lon": 34.7818, "radius_m": 1000}
    )
    assert resp.status_code == 200
    lots = resp.json()["lots"]
    assert all(lot["distance_m"] <= 1000 for lot in lots)
    assert lots == sorted(lots, key=lambda l: l["score"], reverse=True)
```

- [ ] **Step 11: Implement lots routes and service main.py**

`GET /v1/lots/search`: filter by haversine distance ≤ radius, get occupancy for each, score and rank, return. `GET /v1/lots/{id}`: single lot with current occupancy. `POST /v1/lots/ingest`: fetch GIS, upsert lots and snapshots.

- [ ] **Step 12: Implement seed script**

Historical plan note: `scripts/seed_lots.py` was originally planned to generate synthetic history. The production implementation now inserts live GIS lots and snapshots only; forecast bins are trained from repeated real observations.

- [ ] **Step 13: Run all tests, commit**

```bash
pytest tests/public_lots_service/ -v
git add -A
git commit -m "feat: public-lots-service with GIS ingestion, occupancy provider, and ranking"
```

---

### Task 5: Marketplace — Listings, Quotes, and Bookings

**Files:**
- Create: `services/shared/schemas/listing.py`, `services/shared/schemas/booking.py`, `services/marketplace_service/main.py`, `services/marketplace_service/routes/listings.py`, `services/marketplace_service/routes/bookings.py`, `services/marketplace_service/services/listings.py`, `services/marketplace_service/services/quotes.py`, `services/marketplace_service/services/bookings.py`
- Test: `tests/marketplace_service/test_listings.py`, `tests/marketplace_service/test_quotes.py`, `tests/marketplace_service/test_bookings.py`

**Interfaces:**
- Consumes: `get_session`, `Settings`, `Listing`, `AvailabilityWindow`, `Quote`, `Booking`, `Payment` models (task 1); `get_current_user`, `require_role` (task 3)
- Produces:
  - Endpoints: `POST /v1/listings`, `GET /v1/listings/{id}`, `PUT /v1/listings/{id}`, `GET /v1/listings/search?lat=&lon=&radius_m=&start_at=&end_at=&max_price=`
  - Endpoints: `POST /v1/quotes` (body: `{listing_id, start_at, end_at}`) → `QuoteOut(id, total, expires_at)`
  - Endpoints: `POST /v1/bookings` (body: `{quote_id, idempotency_key}`) → `BookingOut`
  - Endpoints: `POST /v1/bookings/{id}/cancel` → `BookingOut`
  - Pydantic: `ListingCreate(lat, lon, city, access_type, parking_right_type, rental_eligibility, availability_windows: list[AvailabilityWindowCreate])`, `ListingOut(...)`, `QuoteOut(id, listing_id, start_at, end_at, total, expires_at)`, `BookingOut(id, listing_id, start_at, end_at, status, payment_status, nav_lat, nav_lon)`

- [ ] **Step 1: Write failing test for listing CRUD with ownership**

```python
# tests/marketplace_service/test_listings.py
async def test_create_listing_as_host(authed_host_client):
    resp = await authed_host_client.post(
        "/v1/listings",
        json={
            "lat": 32.08,
            "lon": 34.78,
            "city": "tel_aviv",
            "access_type": "gate_code",
            "parking_right_type": "owned",
            "rental_eligibility": "permitted",
            "availability_windows": [
                {"start_at": "...", "end_at": "...", "package_type": "hourly", "price": 15.0}
            ],
        },
    )
    assert resp.status_code == 201


async def test_edit_listing_by_other_host_forbidden(authed_host_b_client, listing_of_a):
    resp = await authed_host_b_client.put(
        f"/v1/listings/{listing_of_a}", json={"access_type": "open"}
    )
    assert resp.status_code == 403


async def test_shared_parking_blocked(authed_host_client):
    resp = await authed_host_client.post(
        "/v1/listings",
        json={
            "lat": 32.08,
            "lon": 34.78,
            "city": "tel_aviv",
            "parking_right_type": "shared",
            "rental_eligibility": "unknown",
            "availability_windows": [...],
        },
    )
    assert resp.status_code == 422  # blocked in MVP
```

- [ ] **Step 2: Implement listing routes and service**

CRUD with `require_role("host")`. Ownership check on update/delete. Block `rental_eligibility` not in `["permitted"]` and `parking_right_type` in `["shared", "restricted"]`.

- [ ] **Step 3: Run tests, verify they pass**

- [ ] **Step 4: Write failing test for quote creation and expiry**

```python
# tests/marketplace_service/test_quotes.py
async def test_create_quote_calculates_total(authed_client, listing_with_hourly_15):
    resp = await authed_client.post(
        "/v1/quotes",
        json={
            "listing_id": str(listing_id),
            "start_at": "...",
            "end_at": "...",  # 2 hours
        },
    )
    assert resp.status_code == 201
    assert resp.json()["total"] == "30.00"
    assert "expires_at" in resp.json()


async def test_expired_quote_rejected(authed_client, expired_quote):
    resp = await authed_client.post(
        "/v1/bookings", json={"quote_id": str(expired_quote.id), "idempotency_key": "k1"}
    )
    assert resp.status_code == 410
    assert resp.json()["error"]["code"] == "EXPIRED"
```

- [ ] **Step 5: Implement quote service**

`create_quote(listing_id, start_at, end_at)`: calculate total from availability windows' price × hours. Set `expires_at` = now + 15 minutes. Return `QuoteOut`.

- [ ] **Step 6: Run tests, verify they pass**

- [ ] **Step 7: Write failing test for atomic booking with overlap prevention**

```python
# tests/marketplace_service/test_bookings.py
async def test_booking_confirms_with_valid_quote(authed_client, valid_quote):
    resp = await authed_client.post(
        "/v1/bookings", json={"quote_id": str(valid_quote.id), "idempotency_key": "key1"}
    )
    assert resp.status_code == 201
    assert resp.json()["status"] == "confirmed"


async def test_idempotent_retry_returns_same_booking(authed_client, valid_quote):
    resp1 = await authed_client.post(
        "/v1/bookings", json={"quote_id": str(valid_quote.id), "idempotency_key": "key1"}
    )
    resp2 = await authed_client.post(
        "/v1/bookings", json={"quote_id": str(valid_quote.id), "idempotency_key": "key1"}
    )
    assert resp1.json()["id"] == resp2.json()["id"]


async def test_overlapping_booking_rejected(authed_client, confirmed_booking, overlapping_quote):
    resp = await authed_client.post(
        "/v1/bookings", json={"quote_id": str(overlapping_quote.id), "idempotency_key": "key2"}
    )
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "CONFLICT"


async def test_cancel_releases_inventory(authed_client, confirmed_booking):
    resp = await authed_client.post(f"/v1/bookings/{confirmed_booking.id}/cancel")
    assert resp.status_code == 200
    assert resp.json()["status"] == "cancelled"
```

- [ ] **Step 8: Implement booking service with atomic overlap prevention**

`create_booking(quote_id, idempotency_key, driver_id)`:
1. Check idempotency_key — if exists, return existing booking.
2. Load quote — if `expires_at < now`, raise `EXPIRED` (410).
3. `SELECT ... FROM bookings WHERE listing_id = :lid AND status IN ('confirmed','in_use') AND start_at < :end AND end_at > :start FOR UPDATE` — if any exist, raise `CONFLICT` (409).
4. Insert booking with `status='confirmed'`, create mock `Payment`.
5. Return `BookingOut` with navigation coordinates.

`cancel_booking(booking_id, user_id)`: check ownership + status is cancellable, set `status='cancelled'`.

- [ ] **Step 9: Run tests, verify they pass**

- [ ] **Step 10: Implement listing search endpoint**

`GET /v1/listings/search?lat=&lon=&radius_m=&start_at=&end_at=&max_price=`: filter by distance, availability window overlap, price ≤ max. Return sorted by distance.

- [ ] **Step 11: Implement marketplace-service `main.py`, run all tests, commit**

```bash
pytest tests/marketplace_service/ -v
git add -A
git commit -m "feat: marketplace-service with listings, quotes, atomic bookings, and cancellation"
```

---

### Task 6: AI Service — LangGraph Agent, Tools, and RAG

**Files:**
- Create: `services/ai_service/main.py`, `services/ai_service/routes/assistant.py`, `services/ai_service/agent/graph.py`, `services/ai_service/agent/tools.py`, `services/ai_service/agent/prompts.py`, `services/ai_service/rag/indexer.py`, `services/ai_service/rag/retriever.py`
- Test: `tests/ai_service/test_tool_routing.py`, `tests/ai_service/test_rag.py`

**Interfaces:**
- Consumes: `get_session`, `Settings` (task 1); all service endpoints from tasks 3-5 (called via HTTP)
- Produces:
  - Endpoint: `POST /v1/assistant/query` (body: `{message: str, user_id: UUID, conversation_id: str | None}`) → `{response: str, sources: list[str], tool_calls: list[str], trace_id: str}`
  - LangGraph tools: `search_parking(destination, radius_m, start_at, end_at, max_price) -> list[RankedOption]`, `get_tariff_rules(lot_id) -> TariffInfo`, `get_routine(user_id) -> list[RoutineOut]`, `get_quote(listing_id, start_at, end_at) -> QuoteOut`, `create_hold(quote_id) -> BookingOut`

- [ ] **Step 1: Write failing test for tool routing (golden eval cases)**

```python
# tests/ai_service/test_tool_routing.py
GOLDEN_CASES = [
    {
        "input": "Find parking near Dizengoff tomorrow at 10 AM",
        "expected_tools": ["search_parking"],
    },
    {"input": "How much does Gordon parking cost?", "expected_tools": ["get_tariff_rules"]},
    {"input": "What is my routine?", "expected_tools": ["get_routine"]},
    {"input": "Book this parking space", "expected_tools": ["get_quote", "create_hold"]},
]


@pytest.mark.parametrize("case", GOLDEN_CASES)
async def test_tool_routing(case, mock_services):
    result = await run_agent(case["input"], user_id=test_user_id)
    assert set(result.tools_called) >= set(case["expected_tools"])
```

- [ ] **Step 2: Implement `services/ai_service/agent/prompts.py`**

System prompt in Hebrew: role (parking assistant for Tel Aviv), capabilities (search, tariffs, routines, booking), rules (never invent availability, always cite source, ask for confirmation before booking, respond in Hebrew).

- [ ] **Step 3: Implement `services/ai_service/agent/tools.py`**

Each tool is a LangGraph tool function that calls the corresponding service endpoint via `httpx`:
- `search_parking`: calls `GET public-lots-service/v1/lots/search` + `GET marketplace-service/v1/listings/search`, merges and ranks results
- `get_tariff_rules`: calls `GET public-lots-service/v1/lots/{id}` and returns tariff info
- `get_routine`: calls `GET user-service/v1/routines`
- `get_quote`: calls `POST marketplace-service/v1/quotes`
- `create_hold`: calls `POST marketplace-service/v1/bookings`

- [ ] **Step 4: Implement `services/ai_service/agent/graph.py`**

LangGraph StateGraph: `intent_extraction` → `tool_execution` → `response_generation`. State holds `messages`, `tool_results`, `sources`. Use `langchain_anthropic.ChatAnthropic(model="claude-sonnet-5-5")` with Langfuse callback handler.

- [ ] **Step 5: Run tool routing tests (may need mock services), verify ≥90% pass**

```bash
pytest tests/ai_service/test_tool_routing.py -v
```

- [ ] **Step 6: Write failing test for RAG grounding**

```python
# tests/ai_service/test_rag.py
async def test_rag_returns_source_for_tariff_question(indexed_tariff_docs):
    result = await retrieve("What are the opening hours of Dizengoff parking?")
    assert len(result.chunks) > 0
    assert any("Dizengoff" in chunk.text for chunk in result.chunks)


async def test_rag_no_result_returns_unknown():
    result = await retrieve("What is the price of a parking lot that does not exist?")
    # Should return empty or low-confidence, agent should say "unknown"
```

- [ ] **Step 7: Implement RAG indexer and retriever**

`indexer.py`: `index_documents(docs_dir: str)` reads markdown/text files from S3 or local path, chunks (500 tokens, 100 overlap), embeds with a small embedding model, upserts into pgvector table `rag_chunks(id, content, embedding vector(1536), source, metadata)`.

`retriever.py`: `retrieve(query: str, top_k: int = 5) -> list[RAGChunk]` embeds query, cosine similarity search in pgvector.

- [ ] **Step 8: Implement assistant route and service main.py**

`POST /v1/assistant/query`: authenticate user, run LangGraph agent with Langfuse tracing, return response with sources and trace_id. On LLM failure: return structured error suggesting deterministic search.

- [ ] **Step 9: Run all AI tests, commit**

```bash
pytest tests/ai_service/ -v
git add -A
git commit -m "feat: ai-service with LangGraph agent, tool routing, RAG, and Langfuse tracing"
```

---

### Task 7: React Frontend

**Files:**
- Create: all files under `frontend/`
- Test: manual testing (React component tests optional for MVP)

**Interfaces:**
- Consumes: all backend endpoints from tasks 3-6
- Produces: web UI with map, search, booking flow, and chat

- [ ] **Step 1: Scaffold React app with Vite**

```bash
cd frontend
npm create vite@latest . -- --template react-ts
npm install axios @react-google-maps/api react-router-dom
```

- [ ] **Step 2: Implement auth flow (`AuthProvider.tsx`, `ProtectedRoute.tsx`)**

Google OAuth redirect → callback → store JWT in localStorage → axios interceptor adds `Authorization: Bearer` header. Protected routes redirect to login.

- [ ] **Step 3: Implement `SearchPage.tsx` with Google Maps**

Map centered on Tel Aviv. Search form: destination (autocomplete), date/time, budget, radius. On search: call lots + listings search endpoints, show markers on map (green=available, yellow=limited, red=full, blue=private). Click marker → card with details.

- [ ] **Step 4: Implement `LotCard.tsx` and `ListingCard.tsx`**

Lot card: name, status badge (with staleness warning if >10min), tariff, distance, navigate button (Google Maps link). Listing card: price, availability, distance, "Book" button.

- [ ] **Step 5: Implement `BookingPage.tsx`**

Flow: show quote (price, times) → confirm button → mock payment animation → confirmation with navigation link. Cancel button on confirmed booking.

- [ ] **Step 6: Implement `HostPage.tsx`**

Form to create listing: map pin for location, availability windows (day picker + time range + price), parking right declaration checkbox. List of host's own listings with edit/pause.

- [ ] **Step 7: Implement `ChatPage.tsx` with `ChatWindow.tsx`**

Message input (Hebrew, RTL). Send to `POST /v1/assistant/query`. Display response with source citations. Show tool activity indicators.

- [ ] **Step 8: RTL layout and Hebrew strings**

`direction: rtl` on root. All UI text in Hebrew. Keyboard navigation check on booking flow.

- [ ] **Step 9: Add Vite proxy config for local dev**

`vite.config.ts`: proxy `/api/*` to backend services (user:8001, lots:8002, marketplace:8003, ai:8004).

- [ ] **Step 10: Manual smoke test of full flow, commit**

```bash
git add -A
git commit -m "feat: React frontend with map, search, booking, host management, and AI chat"
```

---

### Task 8: CD Pipeline and Deployment

**Files:**
- Create: `.github/workflows/cd.yml`, `scripts/deploy.sh`, `nginx/just4park.conf`

**Interfaces:**
- Consumes: all services (tasks 1-7)
- Produces: automated deployment to EC2 on merge to main

- [ ] **Step 1: Create nginx reverse proxy config**

`nginx/just4park.conf`: upstream blocks for each service (localhost:8001-8004). Location routing: `/api/users/*` → user-service, `/api/lots/*` → public-lots-service, `/api/marketplace/*` → marketplace-service, `/api/assistant/*` → ai-service, `/` → React static files.

- [ ] **Step 2: Create systemd service files template**

One unit file per service: `just4park-user.service`, etc. WorkingDirectory, ExecStart with uvicorn, Environment file, Restart=always.

- [ ] **Step 3: Create `scripts/deploy.sh`**

Pull latest code, install Python deps in venv, run Alembic migrations, build React frontend, copy static files to nginx root, restart systemd services, reload nginx.

- [ ] **Step 4: Create `.github/workflows/cd.yml`**

Trigger: push to `main`. Steps: SSH to EC2, run `deploy.sh`. Use GitHub secrets for SSH key and EC2 host.

- [ ] **Step 5: Commit**

```bash
git add -A
git commit -m "feat: CD pipeline with nginx, systemd, and automated EC2 deployment"
```

---

### Task 9: Integration Tests and Demo Data

**Files:**
- Create: `tests/integration/test_search_book_flow.py`, `scripts/seed_demo.py`

**Interfaces:**
- Consumes: all services
- Produces: end-to-end test coverage + demo-ready seed data

- [ ] **Step 1: Write integration test for the main flow**

```python
# tests/integration/test_search_book_flow.py
async def test_full_search_to_booking_flow(services_up):
    # 1. Auth: create test user
    # 2. Search: find lots near Dizengoff
    # 3. Verify public lots have status and freshness
    # 4. Create a listing as host
    # 5. Search again: private listing appears
    # 6. Get quote for private listing
    # 7. Create booking with quote
    # 8. Verify booking confirmed
    # 9. Try overlapping booking → 409
    # 10. Cancel booking → inventory released
    # 11. Book again → succeeds
```

- [ ] **Step 2: Write test for concurrent booking overlap**

```python
async def test_concurrent_bookings_only_one_wins(services_up):
    # Create 20 concurrent booking requests for the same slot
    tasks = [create_booking(quote_id, f"key_{i}") for i in range(20)]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    confirmed = [r for r in results if not isinstance(r, Exception) and r.status_code == 201]
    assert len(confirmed) == 1
```

- [ ] **Step 3: Run integration tests**

```bash
pytest tests/integration/ -v
```

- [ ] **Step 4: Create demo seed script**

Historical plan note: `scripts/seed_demo.py` creates demo users, listings, bookings, and routines. Synthetic parking occupancy history was removed so forecasts cannot be influenced by fabricated observations.

- [ ] **Step 5: Run full test suite, commit**

```bash
pytest tests/ -v
git add -A
git commit -m "test: integration tests and demo seed data"
```

---

### Task 10: GIS Ingestion Lambda and Polish

**Files:**
- Create: `lambda/gis_poller/handler.py`, `lambda/gis_poller/requirements.txt`
- Modify: various files for error handling polish

**Interfaces:**
- Consumes: `POST /v1/lots/ingest` (task 4)
- Produces: AWS Lambda that polls GIS every 2-3 minutes via EventBridge

- [ ] **Step 1: Create Lambda handler**

```python
# lambda/gis_poller/handler.py
def handler(event, context):
    # POST to public-lots-service /v1/lots/ingest endpoint
    # Log success/failure to CloudWatch
```

Package with `httpx` as dependency.

- [ ] **Step 2: Document Lambda deployment steps**

Add `docs/aws-setup.md` with EventBridge rule (rate 2 min), Lambda config, SQS queue setup, and IAM roles needed.

- [ ] **Step 3: Final polish pass**

- Verify all services have `/health` endpoints
- Verify structured errors on all non-happy paths
- Verify 10-minute staleness marking works end-to-end
- Verify RTL layout on all pages

- [ ] **Step 4: Update spec if implementation diverged**

Compare `docs/spec.md` with what was built. Update any section that changed.

- [ ] **Step 5: Final commit**

```bash
pytest tests/ -v
git add -A
git commit -m "feat: GIS Lambda, polish, and spec update"
```

---

## Task Dependency Graph

```
Task 1 (scaffold) → Task 2 (CI)
                   → Task 3 (auth) → Task 4 (lots)
                                    → Task 5 (marketplace)
                                    → Task 6 (AI) ← depends on 4 + 5
                                    → Task 7 (UI) ← depends on 3 + 4 + 5 + 6
                   → Task 8 (CD)
Task 9 (integration) ← depends on all services
Task 10 (Lambda + polish) ← depends on 4
```

Tasks 3, 4, 5 can run in parallel after Task 1. Task 6 needs 4 and 5 done. Task 7 needs all backend tasks. Tasks 2 and 8 are independent infrastructure.
