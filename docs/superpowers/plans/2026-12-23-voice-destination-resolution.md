# Voice Destination Resolution Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A spoken place, street or address ("כיכר דיזנגוף", "רחוב בוגרשוב", "רוטשילד 10") reliably becomes search coordinates, in the web panel and the mobile app, with a measured accuracy gate.

**Architecture:** ai-service gets `POST /v1/voice/resolve-destination`. It matches a curated landmark list first, then calls Amazon Location Places `SearchText`, re-ranks results against what was said, checks the service area, and snaps to a landmark within 500 m. Web keeps its offline match as a fast path and falls back to the endpoint. Mobile uses only the endpoint.

**Tech Stack:** Python 3 / FastAPI / pydantic / boto3 `geo-places` (ai-service, pytest with `asyncio_mode=auto`, ruff 0.8.6); React + vitest (web); Expo SDK 52 / React Native + `node --test` (mobile).

**Spec:** [2026-12-23-voice-production-roadmap.md](2026-12-23-voice-production-roadmap.md), sections 2 and 3 (design decisions), 9 (quality gates).

## Global Constraints

- Work only in `/Users/alon/just4park` on branch `devloper`. No merge to `main1`, no deploy, no push without owner approval.
- Every new flag defaults to off. New flag names: `VOICE_RESOLVE_ENABLED=false`.
- Settings (defaults): `VOICE_SNAP_RADIUS_M=500`, `VOICE_SERVICE_CENTER_LAT=32.0780`, `VOICE_SERVICE_CENTER_LON=34.7740`, `VOICE_SERVICE_RADIUS_M=25000`, `VOICE_RESOLVE_CACHE_TTL_S=86400`, `VOICE_RESOLVE_CACHE_MAX=1000`.
- Never log audio, transcripts or destination text. Log `request_id`, stage, outcome, latency, error class only.
- Amazon Location call: `QueryText`, `BiasPosition=[lon, lat]` (note the order), `Filter={"IncludeCountries": ["ISR"]}`, `Language="he"`, `MaxResults=5`. Response fields used: `Title`, `PlaceType`, `Position=[lon, lat]`, `Address.Label`.
- Never speak or show a raw Amazon `Title` as the destination name. Use the landmark name, or `Address.Label` up to the first comma.
- Booking, payment, cancellation and appeals stay blocked by voice (existing server-side block is unchanged).
- Ruff 0.8.6 format and lint must pass. Resource names and descriptions use hyphens, no em dashes.
- Hebrew strings are UTF-8 in source. Hebrew test inputs are written as literal Hebrew.

## Review Focus

1. **"רוטשילד 10 תל אביב"**: Amazon returned Bat Yam first. The city the user said must win (Task 3).
2. **Duplicate results for one place ("הבימה" came back twice within 100 m) versus two real places with the same name more than 400 m apart**: only the second is ambiguous and asks the user (Task 3).
3. **Garbled `Title` ("ת ככ זנגף שתפת מגבלת")**: never reaches the user (Task 3 label rule).
4. **Outside the service area (Eilat, Jerusalem) and gibberish**: clear message, no search (Tasks 3, 6).
5. **No transcript or destination text in logs, even on errors** (Task 5).

---

## File Structure

| File | Responsibility |
|---|---|
| `services/ai_service/voice/landmarks.json` | Curated landmarks (id, name, lat, lon, aliases). Copy of `frontend/src/lib/places.ts`. |
| `services/ai_service/voice/landmarks.py` | Load landmarks, fuzzy name match, nearest-landmark lookup. |
| `services/ai_service/voice/places_client.py` | `PlaceSearcher` protocol and the Amazon Location adapter. |
| `services/ai_service/voice/resolve.py` | Resolution rules (rank, area, snap, ambiguity) and the TTL cache. |
| `services/ai_service/routes/voice.py` | New route `POST /v1/voice/resolve-destination`. |
| `tests/ai_service/test_voice_landmarks.py`, `test_voice_places_client.py`, `test_voice_resolve.py`, `test_voice_resolve_route.py` | Unit tests with fakes. |
| `tests/ai_service/fixtures/location_places_samples.json` | Real Amazon responses captured once. |
| `tests/ai_service/golden/voice_destinations.json`, `test_voice_destinations_live.py` | Opt-in live gold set (60 utterances). |
| `frontend/src/api/services.ts`, `components/VoiceSearchPanel.tsx` | Web client and fallback. |
| `frontend/src/lib/landmarks-sync.test.ts` | Fails when the two landmark lists drift. |
| `frontend-mobile/src/api/client.ts`, `src/voice/*.ts`, `app/(tabs)/index.tsx` | Mobile client and flow. |

---

### Task 1: Landmarks module and Amazon Location access check

**Files:**
- Create: `services/ai_service/voice/landmarks.json`, `services/ai_service/voice/landmarks.py`
- Test: `tests/ai_service/test_voice_landmarks.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class Landmark: id: str; name: str; lat: float; lon: float; aliases: tuple[str, ...]`
  - `LANDMARKS: tuple[Landmark, ...]`
  - `def skeleton(token: str) -> str` (Hebrew tokens lose `י` and `ו`; non-Hebrew unchanged; never returns empty)
  - `def match_landmark(text: str) -> Landmark | None` (None when absent or ambiguous)
  - `def nearest_landmark(lat: float, lon: float, max_m: float) -> tuple[Landmark, float] | None`
  - `def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float`

- [ ] **Step 1: Verify Amazon Location access with the project's credentials** (not the MCP session): run `aws geo-places search-text --query-text "כיכר דיזנגוף" --language he --filter '{"IncludeCountries":["ISR"]}' --bias-position 34.7745 32.0777 --region us-east-1 --profile default`. Expected: JSON with `ResultItems`. If `AccessDeniedException`, stop and report the missing permission `geo-places:SearchText` to the owner.
- [ ] **Step 2: Create `landmarks.json`** from the 25 entries of `PLACES` in `frontend/src/lib/places.ts` (same ids, names, coordinates, aliases).
- [ ] **Step 3: Write failing tests** in `test_voice_landmarks.py`:
  - `test_match_exact_name`: `match_landmark("כיכר דיזנגוף").id == "dizengoff"`
  - `test_match_defective_and_plene_spelling`: `match_landmark("כיכר דיזינגוף").id == "dizengoff"`; `match_landmark("דיזנגוף").id == "dizengoff"`
  - `test_match_hebrew_prefix`: `match_landmark("בשרונה").id == "sarona"`; `match_landmark("לנמל יפו").id == "jaffa"`
  - `test_match_english_alias`: `match_landmark("Dizengoff Square").id == "dizengoff"`
  - `test_no_match`: `match_landmark("כיכר ציון") is None`; `match_landmark("") is None`
  - `test_nearest_landmark_within_radius`: `nearest_landmark(32.0761, 34.7711, 500)` returns `(landmark with id "dizengoff", distance between 340 and 400)`
  - `test_nearest_landmark_beyond_radius`: `nearest_landmark(32.0761, 34.7711, 200) is None`
- [ ] **Step 4: Run** `pytest tests/ai_service/test_voice_landmarks.py -v`. Expected: FAIL (module missing).
- [ ] **Step 5: Implement** `landmarks.py`. Port the matching rules of `frontend/src/lib/voiceCommand.ts` (`normalizeTranscript`, `skeleton`, exact, contained, then partial of length 3 or more; the single-letter `ב/ל/מ` prefix retry when the first token is longer than 3). Return `None` when more than one landmark matches.
- [ ] **Step 6: Run the tests.** Expected: PASS.
- [ ] **Step 7: Commit** `git add services/ai_service/voice/landmarks.* tests/ai_service/test_voice_landmarks.py && git commit -m "feat(voice): landmark list with fuzzy Hebrew match and nearest lookup"`.

### Task 2: Amazon Location adapter

**Files:**
- Create: `services/ai_service/voice/places_client.py`, `tests/ai_service/fixtures/location_places_samples.json`
- Test: `tests/ai_service/test_voice_places_client.py`

**Interfaces:**
- Consumes: `settings.AWS_REGION`.
- Produces:
  - `@dataclass(frozen=True) class PlaceCandidate: title: str; label: str; place_type: str; lat: float; lon: float`
  - `class PlaceSearchError(Exception)`
  - `class PlaceSearcher(Protocol): async def search(self, text: str, bias_lat: float, bias_lon: float, max_results: int = 5) -> list[PlaceCandidate]`
  - `class AmazonPlaceSearcher: def __init__(self, region: str, client_factory: Callable[[], Any] | None = None)`

- [ ] **Step 1: Capture fixtures.** Run the ten queries used in the roadmap (כיכר דיזנגוף, כיכר דיזינגוף, רחוב בוגרשוב, בוגרשוב תל אביב, הבימה, שוק הכרמל, קניון עזריאלי, דיזנגוף סנטר, רוטשילד 10 תל אביב, הרצל 5 תל אביב) once against AWS and store the raw `ResultItems` per query in `location_places_samples.json`. Commit the file.
- [ ] **Step 2: Write failing tests:**
  - `test_search_sends_expected_parameters`: a fake client records the call; assert `QueryText`, `BiasPosition == [34.7745, 32.0777]` (lon first), `Filter == {"IncludeCountries": ["ISR"]}`, `Language == "he"`, `MaxResults == 5`.
  - `test_maps_items`: a fake returning the `רחוב בוגרשוב` fixture yields one `PlaceCandidate` with `lat == 32.0761`, `lon == 34.77109`, `place_type == "PointOfInterest"`.
  - `test_empty_results_returns_empty_list`.
  - `test_client_error_raises_place_search_error`: the fake raises `botocore.exceptions.ClientError`; expect `PlaceSearchError`.
- [ ] **Step 3: Run.** Expected: FAIL.
- [ ] **Step 4: Implement** `AmazonPlaceSearcher.search` with `asyncio.to_thread` around the boto3 `geo-places` `search_text` call. The client is built per call so credentials refresh (same pattern as `make_bedrock_client`). Wrap `ClientError`, `BotoCoreError` in `PlaceSearchError` without including the query text in the message.
- [ ] **Step 5: Run.** Expected: PASS.
- [ ] **Step 6: Commit** `feat(voice): Amazon Location place search adapter`.

### Task 3: Resolution rules

**Files:**
- Create: `services/ai_service/voice/resolve.py`
- Test: `tests/ai_service/test_voice_resolve.py`

**Interfaces:**
- Consumes: `Landmark`, `match_landmark`, `nearest_landmark`, `haversine_m`, `skeleton` (Task 1); `PlaceSearcher`, `PlaceCandidate`, `PlaceSearchError` (Task 2).
- Produces:
  - `class ResolvedCandidate(BaseModel): label: str; latitude: float; longitude: float`
  - `class Resolution(BaseModel): status: Literal["resolved","ambiguous","not_found","out_of_area"]; label: str | None; latitude: float | None; longitude: float | None; source: Literal["landmark","geocoded","snapped"] | None; spoken_as: str | None; distance_to_landmark_m: int | None; confidence: Literal["high","medium","low"]; candidates: list[ResolvedCandidate]`
  - `@dataclass(frozen=True) class ResolveConfig: snap_radius_m: int; center_lat: float; center_lon: float; service_radius_m: int`
  - `async def resolve_destination(text: str, searcher: PlaceSearcher, config: ResolveConfig) -> Resolution`

Rules (decided, not open):
1. Landmark match: `status="resolved"`, `source="landmark"`, `confidence="high"`, no searcher call.
2. Otherwise call `searcher.search(text, center_lat, center_lon)`. Empty list: `not_found`.
3. Re-rank: score = number of query tokens (3 or more letters, compared by `skeleton`) that appear in the candidate `label` tokens; sort by score descending, stable on Amazon order.
4. The best candidate farther than `service_radius_m` from the center: `out_of_area` with its label.
5. Label = `label` text before the first comma. Never `title`.
6. Ambiguous only when the two best in-area candidates have equal skeleton-normalized labels and are more than 400 m apart: `status="ambiguous"`, up to 3 `candidates`.
7. Snap: if `nearest_landmark(best, snap_radius_m)` exists, `source="snapped"`, coordinates and `label` of the landmark, `spoken_as` the geocoded label, `distance_to_landmark_m` set. Otherwise `source="geocoded"`, `confidence="medium"`, or `"high"` when the place type is `PointAddress` or `Street`.
8. `PlaceSearchError` propagates (route maps it to 503).

- [ ] **Step 1: Write failing tests** with a `FakeSearcher(candidates)`. Build candidates from `location_places_samples.json`:
  - `test_landmark_name_skips_search`: "כיכר דיזינגוף" resolves as landmark; `FakeSearcher.calls == 0`.
  - `test_street_snaps_to_nearby_landmark`: "רחוב בוגרשוב" with the Bograshov fixture and `snap_radius_m=500` gives `source == "snapped"`, `label == "כיכר דיזנגוף"`, `spoken_as` starting with "רחוב בוגרשוב", `300 <= distance_to_landmark_m <= 400`.
  - `test_street_beyond_snap_radius_is_geocoded`: same input with `snap_radius_m=200` gives `source == "geocoded"` and the street coordinates.
  - `test_city_in_query_beats_amazon_order`: "רוטשילד 10 תל אביב" with the fixture where Bat Yam is first returns a label containing "תל אביב".
  - `test_raw_title_never_used_as_label`: the Dizengoff-Square fixture whose first item has the garbled title yields a label without "זנגף שתפת".
  - `test_two_same_name_places_far_apart_is_ambiguous`: two candidates, equal label, 600 m apart gives `status == "ambiguous"` and 2 candidates.
  - `test_two_same_name_places_close_are_one_place`: 80 m apart gives `status == "resolved"`.
  - `test_out_of_area`: a candidate at Eilat (29.5577, 34.9519) gives `out_of_area`.
  - `test_no_results`: empty searcher gives `not_found`.
  - `test_searcher_error_propagates`: `pytest.raises(PlaceSearchError)`.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement** `resolve.py` per the rules above.
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit** `feat(voice): destination resolution rules with re-ranking, snap and area check`.

### Task 4: Resolution cache

**Files:**
- Modify: `services/ai_service/voice/resolve.py`
- Test: `tests/ai_service/test_voice_resolve.py`

**Interfaces:**
- Produces: `class ResolutionCache: def __init__(self, ttl_s: int, max_items: int, clock: Callable[[], float] = time.monotonic)`, with `get(key: str) -> Resolution | None` and `put(key: str, value: Resolution) -> None`; `def cache_key(text: str) -> str` (normalized with the same normalization as the landmark match, no user data).

- [ ] **Step 1: Write failing tests:** `test_hit_within_ttl`, `test_expires_after_ttl` (fake clock), `test_evicts_oldest_beyond_max_items`, `test_only_resolved_and_ambiguous_are_cached` (a `not_found` or an error is never stored), `test_cache_key_ignores_case_spacing_and_punctuation`.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement** with an `OrderedDict`; single worker per process, so no lock.
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit** `feat(voice): TTL cache for destination resolution`.

### Task 5: Route, flag and privacy

**Files:**
- Modify: `services/shared/config.py` (settings from Global Constraints), `services/ai_service/routes/voice.py`
- Test: `tests/ai_service/test_voice_resolve_route.py`

**Interfaces:**
- Consumes: `resolve_destination`, `ResolutionCache`, `ResolveConfig`, `AmazonPlaceSearcher`.
- Produces: `POST /v1/voice/resolve-destination`; body `{"text": str}` (1 to 200 characters); response `Resolution` plus `request_id: str`; `def get_place_searcher() -> PlaceSearcher` (override point for tests); error codes reuse `VOICE_TRANSCRIPTION_UNAVAILABLE` (503) with the existing Hebrew message.

- [ ] **Step 1: Write failing tests** (pattern: `test_voice_interpret_route.py`, override `get_place_searcher` and `get_current_user`):
  - `test_disabled_flag_returns_503_and_does_not_search`
  - `test_requires_login` (no override of `get_current_user` returns 401)
  - `test_resolves_street_and_returns_request_id`: "רחוב בוגרשוב" returns 200, `source == "snapped"`, `request_id.startswith("voice-")`.
  - `test_validation`: empty text and 201 characters return 422.
  - `test_search_failure_returns_503`
  - `test_second_identical_request_hits_cache`: searcher called once for two requests.
  - `test_logs_never_contain_destination_text`: with `caplog`, a successful request and a failing request produce no record whose message or args contain "בוגרשוב".
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement** the route and settings. The cache is a module-level `ResolutionCache` built from settings. Wrap the call in `asyncio.wait_for(..., settings.VOICE_TIMEOUT_SECONDS)`; timeout maps to 503.
- [ ] **Step 4: Run** `pytest tests/ai_service -k voice -v` and `ruff check . && ruff format --check .`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(voice): resolve-destination endpoint behind VOICE_RESOLVE_ENABLED`.

### Task 6: Live gold set and quality gate

**Files:**
- Create: `tests/ai_service/golden/voice_destinations.json`, `tests/ai_service/test_voice_destinations_live.py`
- Modify: `pyproject.toml` (register marker `live_voice` if markers are strict)

**Interfaces:**
- Gold item: `{"say": str, "expect": "resolved"|"ambiguous"|"not_found"|"out_of_area"|"blocked", "lat": float|null, "lon": float|null, "tolerance_m": int}`.

- [ ] **Step 1: Write the 60-item gold file.** Groups (counts): landmark spelling variants (12), streets (10: בוגרשוב, בן יהודה, אלנבי, דיזנגוף, רוטשילד...), numbered addresses (8, including "רוטשילד 10 תל אביב"), points of interest (8: עזריאלי, שרונה, הבימה, שוק הכרמל...), Hebrew prefixes ב/ל/מ (4), English names (4), ambiguous (2), out of area (4: אילת, ירושלים, חיפה, באר שבע), gibberish (3), blocked actions (5: תזמין, תשלם, תבטל, ערער, החזר). Expected coordinates for in-area items are taken from the Amazon fixtures or the landmark list and checked by hand.
- [ ] **Step 2: Write the live test** (skipped unless `J4P_LIVE_VOICE=1`): for each item, run the real `interpret_transcript` (Haiku) then `resolve_destination` (Amazon). Count pass when the expected status holds and, for resolved items, the distance to the expected point is within `tolerance_m` (default 150). Blocked items pass only if the interpretation is `unsupported` with `reason="blocked_action"`. Print a table of failures and assert: in-area accuracy at least 95%, blocked 100%, out-of-area and gibberish 100%, resolve median latency under 600 ms.
- [ ] **Step 3: Run once**: `J4P_LIVE_VOICE=1 pytest tests/ai_service/test_voice_destinations_live.py -v -s` with fresh AWS credentials. Save the result table to `docs/voice-destination-eval-2026-12-23.md`.
- [ ] **Step 4: For each failure** decide: fix the resolver rules (add a fixture-based unit test first), adjust the interpret prompt (Task 7), or correct the gold item if it was wrong. Re-run until the gates pass.
- [ ] **Step 5: Commit** `test(voice): live gold set and destination quality gate`.

### Task 7: Interpretation prompt tuning (only for failures found in Task 6)

**Files:**
- Modify: `services/ai_service/voice/bedrock_model.py` (`build_system_prompt`)
- Test: `tests/ai_service/test_voice_interpret_route.py`

- [ ] **Step 1:** For each gold item whose failure comes from `destination_text` (for example the model returns "רחוב בוגרשוב" with "תל אביב" appended, or drops a street number), add a failing assertion to `test_voice_interpret_route.py` that pins the required prompt rule (the test reads `build_system_prompt(...)` and asserts the rule sentence is present), plus the live gold case that proves it.
- [ ] **Step 2:** Edit the prompt minimally; re-run the live gold set. Expected: previously failing items pass, no new failures.
- [ ] **Step 3: Commit** `fix(voice): interpretation prompt rules for streets and addresses`.

### Task 8: Web client fallback

**Files:**
- Modify: `frontend/src/api/services.ts` (`voiceApi.resolve`), `frontend/src/components/VoiceSearchPanel.tsx`, `frontend/src/lib/voice.ts` (strings)
- Create: `frontend/src/lib/landmarks-sync.test.ts`
- Test: `frontend/src/components/VoiceSearchPanel.test.tsx`

**Interfaces:**
- Consumes: the endpoint from Task 5.
- Produces: `interface VoiceResolution` (fields as `Resolution` plus `request_id`); `voiceApi.resolve(text: string, signal?: AbortSignal): Promise<VoiceResolution>`; strings `voiceHe.snapped(spoken: string, landmark: string)` = "בוגרשוב, מחפש ליד כיכר דיזנגוף" pattern, `voiceHe.outOfArea`, `voiceHe.pickOne`.

- [ ] **Step 1: Write failing tests** (mock `voiceApi`):
  - `test_falls_back_to_resolver_when_local_match_fails`: transcript "חניה ברחוב בוגרשוב", local parse fails, resolver returns a snapped result, the panel shows `voiceHe.detected("כיכר דיזנגוף")` and the snap note, and confirming calls `onConfirmDestination({name:"כיכר דיזנגוף", lat, lon})`.
  - `test_ambiguous_resolution_shows_candidate_buttons`.
  - `test_out_of_area_shows_message_and_no_search`.
  - `test_resolver_unavailable_keeps_manual_flow` (503 leaves the existing "לא הצלחנו להבין את היעד" path).
  - `landmarks-sync.test.ts`: reads `services/ai_service/voice/landmarks.json` with `fs` (skipped when the file is not reachable, as in the Docker mount) and asserts the ids, names and coordinates equal `PLACES`.
- [ ] **Step 2: Run** `npx vitest run src/components/VoiceSearchPanel.test.tsx src/lib/landmarks-sync.test.ts`. Expected: FAIL.
- [ ] **Step 3: Implement.** In `handleAudio`, after the local parse and the existing model step, when `found` is not ok and a destination text exists, call `voiceApi.resolve`; map `resolved` to `pendingRef`, `ambiguous` to candidate buttons, `out_of_area` and `not_found` to messages.
- [ ] **Step 4: Run** the web voice tests, `npx tsc --noEmit`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(web): resolve spoken streets and places through the server`.

### Task 9: Mobile client and unit-test harness

**Files:**
- Modify: `frontend-mobile/src/api/client.ts` (`voice.resolve`), `src/voice/useVoiceSearch.ts`, `src/voice/plan.ts` and `src/voice/answer.ts` and `src/voice/vad.ts` (relative imports only, no `@/` alias), `app/(tabs)/index.tsx`, `src/i18n/he.ts`, `package.json` (script `"test": "node --experimental-strip-types --test src/voice/*.test.ts"`)
- Create: `src/voice/announce.ts`, `src/voice/vad.test.ts`, `src/voice/answer.test.ts`, `src/voice/plan.test.ts`, `src/voice/announce.test.ts`

**Interfaces:**
- Produces: `type VoiceResolution = {...same fields as the server model, camelCase not applied}`; `voice.resolve(text: string): Promise<VoiceResolution & { request_id: string }>`; `function announceResolution(r: VoiceResolution): { message: string; needsConfirmation: boolean }` in `announce.ts` (pure, no imports from React or Expo).
- Hook option replaced: `onSearch: (s: VoiceSearch & { resolved: { label: string; lat: number; lng: number } }) => Promise<SearchOutcome>`; new option `resolve: (text: string) => Promise<VoiceResolution>`.

- [ ] **Step 1: Move the ad hoc checks into real tests.** `vad.test.ts` (speech then 1.2 s silence ends; nothing said gives `no_speech`; 0.5 s pause continues; noisy floor at -30 dB still ends; endless talking is cut at 15 s), `answer.test.ts` ("כן." is yes, "לא תודה" is no, a full sentence is null), `plan.test.ts` (blocked reason becomes a message; `follow_up="cheaper"` becomes a sort; a spoken place with `follow_up="next"` is a search, not a read), and `announce.test.ts`:
  - snapped: `announceResolution` for `spoken_as="רחוב בוגרשוב"`, `label="כיכר דיזנגוף"` returns a message containing both names and `needsConfirmation === false`
  - ambiguous: `needsConfirmation === true`
  - `out_of_area` and `not_found`: message set, no confirmation.
- [ ] **Step 2: Run** `npm test` in `frontend-mobile`. Expected: FAIL (`announce.ts` missing; alias imports break `plan.ts`).
- [ ] **Step 3: Implement** `announce.ts`, relative imports, the `resolve` call, and the hook flow: before searching, call `resolve`; `resolved` or `snapped` says the message from `announceResolution` and searches at the returned coordinates; `ambiguous` asks "התכוונת ל...?" through the existing pending/confirm path; `out_of_area` and `not_found` speak the message and stop. Remove `Location.geocodeAsync` from `index.tsx`.
- [ ] **Step 4: Run** `npm test` and `npx tsc --noEmit`. Expected: PASS.
- [ ] **Step 5: Real run** on the phone (Metro through caddy as in the session notes, with `scripts/dev-refresh-ai-aws.sh` running and the flags on): say "חניה ליד כיכר דיזנגוף" and "חניה ברחוב בוגרשוב". Expected: both search around כיכר דיזנגוף; the second one announces the snap.
- [ ] **Step 6: Commit** `feat(mobile): resolve destinations through the server, add unit tests for the voice code`.

---

## Self-Review

- **Spec coverage:** roadmap section 3 items 1 to 6 map to Tasks 1 to 5 and 8, 9; the quality gates of section 9 for accuracy, safety, out-of-area, latency and privacy are asserted in Tasks 5 and 6. Roadmap phases 4 to 7 (device reliability, IAM as code, telemetry, store readiness, rollout) are intentionally outside this plan; each needs its own plan after Task 9.
- **Type consistency:** `Resolution`, `ResolvedCandidate`, `ResolveConfig` are defined in Task 3 and used as named in Tasks 4, 5, 8, 9. `PlaceSearcher.search` signature is identical in Tasks 2, 3, 5.
- **Open decisions:** snap radius, service area and cost cap are owner decisions (roadmap D1 to D3); the defaults above are used until the owner changes them.
