# Voice interface: technical design and API contract (Phase 1)

> **After merging `devloper` (read this first).** The voice layer in this repository is now the one from `devloper`: `POST /api/assistant/v1/voice/transcriptions`, `/interpret` and `/resolve-destination` on the server, `frontend/src/components/VoiceSearchButton.tsx` on the web and `frontend-mobile/src/voice/` plus `VoiceButton` on the map screen. The earlier voice implementation described in sections 1 to 8 below (`/voice/transcribe`, the browser-side `parseVoiceCommand`, `VoiceSearchPanel`, follow-up commands on mobile, `scripts.voice_eval`, the `VOICE_STT_PROVIDER` and `VOICE_S3_*` settings) was removed in the merge and is kept here only as history. The draft CloudFormation template in `infra/aws/just4park-voice-staging.yaml` was written for those removed settings and must be reviewed against `devloper`'s voice configuration before anyone uses it. What this branch adds on top of `devloper` is outside voice: saved lots (backend, web, mobile), saved places on mobile, bookings and appeals tabs, Google sign-in on mobile and the contract fixtures.

Status: Phases 1-8 prepared (web voice search complete behind flags; mobile voice layer and AWS staging template are drafts; nothing deployed or tried on a device) behind flags (`VITE_VOICE_ENABLED`, `VOICE_ENABLED`). The Amazon Transcribe provider is tested only against fakes; it has not run against real AWS.

## 1. What exists today (verified in the code)

| Area | Finding |
|---|---|
| Search form | `frontend/src/pages/SearchPage.tsx` (1103 lines) keeps `form.destinationLabel/Lat/Lon`. `onSubmit` requires a confirmed destination (`confirmedDest`) and calls `runSearch`. |
| Destination input | `components/AddressInput.tsx` reports coordinates only when the user picks a suggestion from `PLACES`; typing reports `null`. |
| Places | `lib/places.ts` has 24 curated Tel Aviv places with Hebrew names and aliases. `filterPlaces(query)` is a substring match on the whole query, so a full sentence matches nothing. |
| Lot search | `lotsApi.searchV2` posts `{destination:{lat,lon}, origin?, arrival_at?, exit_at?, duration_minutes?, radius_m, max_walking_distance_m, parking_kind, routing_enabled, ...}` to `/api/lots/v1/lots/search/v2`. Pricing and availability predictions come back in that response, so reusing it keeps them. |
| Backend | Separate FastAPI services (user 8001, public-lots 8002, marketplace 8003, ai 8004, appeals 8005). `ai_service` already has an authenticated route (`/v1/assistant/query`, `get_current_user`) and a 20 req/min per-IP limit via `services/shared/middleware.py` (disabled in `dev` and `test`). |
| AWS | `boto3` is already a dependency and used for S3 and Bedrock. `AWS_REGION=us-east-1` in `.env.example`. |
| Uploads | `appeals_service` and `cv_edge_service` already accept `UploadFile`; `python-multipart` is installed. |
| Voice | No recording, speech or audio code exists in the frontend, mobile app or backend. |

## 2. Design

```
Browser (MediaRecorder, max 20 s)
  -> POST /api/assistant/v1/voice/transcribe   (audio, JWT)
  <- { transcript, language }
  editable transcript shown to the user
  -> POST /api/assistant/v1/voice/parse        ({ transcript })
  <- { intent, destination, matches[], status }
  user confirms the matched place
  -> existing lotsApi.searchV2 flow (unchanged)
```

Voice only fills the destination. The user always confirms the place before the existing search runs, so manual search stays the fallback and no search happens on a misheard destination.

### Where it lives
A new router in `ai_service` (`routes/voice.py`). It already owns authenticated, rate-limited, AI-style traffic and its URL prefix is proxied already. No new service or port.

### Speech to text (to be decided by the owner)
Recommended: Amazon Transcribe with `he-IL`, because AWS access, billing and IAM already exist.

Open points I could not verify from this environment (no AWS documentation access here), to confirm before Phase 3:
1. Hebrew (`he-IL`) support for streaming vs batch jobs.
2. Which browser audio containers each mode accepts. Chrome and Android record WebM/Opus; Safari and iPhone record MP4/AAC.
3. Batch needs an S3 upload and polling, which adds seconds of latency; streaming needs a WebSocket relay.

Fallback if Transcribe latency or accuracy is poor: a second provider behind the same `SpeechToText` interface.

### Intent and destination (Phase 4)
1. Deterministic first: strip Hebrew command prefixes ("תמצא לי חניה ליד", "חניה ב..."), normalise, then match against `PLACES` names and aliases (exact, then fuzzy). This is free and testable.
2. Only if that finds nothing, an optional LLM extraction through the existing assistant provider, with a strict JSON schema.
3. Result `status`: `matched` (one place), `ambiguous` (several, ask the user), `not_found` (offer manual search), `unsupported` (not a parking search).

### Phase 4 as built: parsing runs in the browser
The `/v1/voice/parse` endpoint proposed above was not built. The curated places exist only in `frontend/src/lib/places.ts`, so a backend parser would need a second copy that can drift, and parsing needs no network call. `parseVoiceCommand` (`frontend/src/lib/voiceCommand.ts`) is a pure function that returns the same shape as the contract (`intent`, `language`, `destination`, `status`, `matches`). Rules:
- Full match of a place name or alias (an attached Hebrew prefix such as "ב" or "ל" is accepted), otherwise a partial match where every non-filler word appears in the place name.
- One place: `matched`; several: `ambiguous` (the user picks); none: `not_found` (never guessed).
- No parking word and no place, or a booking/payment word without a parking word: `unsupported`.
- The user must confirm the place (or pick one) before it is written to the destination field; editing the transcript clears the confirmation.
An LLM fallback and geocoding for places outside the 24 curated ones are not implemented. If the backend ever needs the same parsing, move the places list to a shared JSON file first.

### Phase 5 as built: confirming a place runs the normal search
The confirm tap (or the pick, when several places fit) is the single confirmation. It writes the destination exactly as the address field does, then starts the same search as the search button (`startSearch` in `SearchPage.tsx`, which calls `lotsApi.searchV2`), so pricing, availability predictions, the map and the results list are unchanged. A search needs no extra voice-specific parameters. If the search fails, the usual error is shown and the transcript and recognised place stay on screen so the user can retry or search manually. As with a manual search without a route estimate, private listings are only searched once an arrival time is confirmed.

### Privacy and cost controls
- Audio is processed in memory or a private S3 prefix and deleted right after transcription; retention target 0 days. The transcript is not stored by default.
- Hard limits: 20 s, 1 MB, allowed types only, JWT required, per-user limit (proposal: 10 requests/min, 100/day), 15 s timeout, and a monthly Transcribe budget alarm.
- Microphone permission is requested only after the user presses the button. A one-line notice says audio is sent for transcription.
- Disabled by a flag (`VOICE_ENABLED`); when off or failing, the UI shows the normal search form.

## 3. API contract (proposal)

All routes require `Authorization: Bearer <jwt>` and are served under `/api/assistant`.

### `POST /v1/voice/transcribe`
Request: `multipart/form-data`, field `audio` (`audio/webm`, `audio/ogg`, `audio/mp4`, `audio/wav`; max 1 MB; max 20 s), optional `language` (default `he-IL`).

Response `200`:
```json
{ "transcript": "תמצא לי חניה ליד שרונה", "language": "he-IL", "duration_ms": 3400 }
```
Optional form field `duration_ms` (client-reported; over 20 s is rejected, the byte limit is what bounds the audio on the server).

Errors use the repo error body `{error:{code,message}}`: `400 VOICE_INVALID_AUDIO` (also wrong container bytes or unsupported language), `413 VOICE_AUDIO_TOO_LARGE`, `415 VOICE_UNSUPPORTED_MEDIA`, `422 VOICE_NO_SPEECH`, `429 VOICE_RATE_LIMITED`, `503 VOICE_UNAVAILABLE`, `504 VOICE_TIMEOUT`.

### `POST /v1/voice/parse`
Request: `{ "transcript": "תמצא לי חניה ליד שרונה" }`

Response `200`:
```json
{
  "intent": "search_parking",
  "language": "he",
  "destination": "שרונה",
  "status": "matched",
  "matches": [{ "id": "sarona", "name": "שרונה", "lat": 32.0719, "lon": 34.7872, "score": 1.0 }]
}
```
`intent` is `search_parking` or `unsupported`. `status` is `matched`, `ambiguous`, `not_found` or `unsupported`. Coordinates come only from the curated places list; an unknown destination is never guessed.

## 4. Frontend integration points
- New `components/VoiceSearchButton.tsx` and `hooks/useVoiceRecorder.ts` (start, stop, cancel, 20 s cap, permission errors).
- `SearchPage.tsx`: on a confirmed match, set `destinationLabel/Lat/Lon` exactly as `AddressInput.onChange` does. Then the user presses the existing search, or one confirm button runs `onSubmit`.
- On any error the transcript stays in the field and the manual form stays usable.
- Hebrew strings go in `i18n/he.ts`.

## 5. Risks
- Hebrew accuracy on place names and background noise is unmeasured; Phase 6 must measure it on real recordings.
- Only 24 curated places: many real requests will return `not_found` until geocoding is added (Phase 4, optional).
- Safari/iPhone audio format and permission behaviour needs a physical-device test.
- The current AWS credentials and IAM permissions for Transcribe have not been checked.

## 6. Decisions needed from the owner
1. Transcribe as the first provider, batch or streaming.
2. Transcript and audio retention (proposal: none stored).
3. Per-user limits and the monthly budget cap.
4. Whether a successful voice match should run the search immediately or wait for one confirm tap (proposal: one confirm tap).

## 7. Phase 6: testing status and how to run it

| Area | How | Status |
|---|---|---|
| Recording, stop, cancel, 20 s limit, permission errors, unmount cleanup | `frontend/src/components/VoiceSearchButton.test.tsx` (fake microphone and recorder) | automated, passing |
| Transcript editing, destination parsing, unknown and ambiguous places, unsupported commands | `VoiceSearchButton.test.tsx`, `frontend/src/lib/voiceCommand.test.ts` | automated, passing |
| Voice confirm runs `searchV2`, results shown, search failure keeps the transcript | `frontend/src/pages/SearchPage.voice.test.tsx` | automated, passing |
| Transcription endpoint validation, limits, timeout, temporary audio cleanup | `tests/ai_service/test_voice.py` (fake provider and fake AWS clients) | automated, passing |
| Real browser: microphone, upload, confirm, results; permission denied; network failure; 503 | `frontend/e2e/voice-search.spec.ts`, Chromium with a fake microphone | automated, passing |
| Accuracy and latency | `python -m scripts.voice_eval` (word and character error rate, p50/p95) | script ready, **not run**: needs real recordings and a live provider |
| Safari, iPhone, Android, real microphones | manual checklist below | **not done** |

Run the browser tests with `VITE_VOICE_ENABLED=true` (the Playwright config sets it for the dev server it starts). The spec is Chromium-only because only Chromium has a fake microphone. If the installed Chromium build differs from the one Playwright expects, set `E2E_CHROMIUM_PATH` to the browser executable.

### Manual device checklist
Repeat on Chrome desktop, Android Chrome, Safari desktop and iPhone Safari (over HTTPS; browsers refuse the microphone on plain HTTP outside localhost):
1. First press shows the permission prompt; allow it and see the timer.
2. Stop sends the recording and shows an editable transcript within a few seconds.
3. Deny the permission (and, separately, block it in browser settings): a Hebrew message appears and the manual field still works.
4. Cancel mid-recording: nothing is sent and the microphone indicator in the browser turns off.
5. Hold the recording past 20 s: it stops by itself with the limit message.
6. Switch tabs or lock the phone while recording; confirm the recording ends cleanly and the microphone is released.
7. Turn off the network before stopping: an error appears and manual search works.
8. Say "תמצא לי חניה ליד שרונה", confirm the place: lots appear on the map and in the list.
9. Try a noisy room, a quiet room, and a place outside the 24 curated places (expect "not found").
10. Note the audio container each browser produced (WebM or MP4) and whether the backend accepted it.

### Measuring accuracy and response time
Record 30 or more phrases per device with `expected` text in a manifest, keep them out of git, and run `VOICE_EVAL_TOKEN=<jwt> python -m scripts.voice_eval --manifest <path>`. Suggested acceptance thresholds, to be agreed by the owner before the run: mean word error rate at most 0.15 on place names, p95 latency at most 8 s.

## 8. Phase 7: follow-up voice commands (as built)

Spoken after a search, in Hebrew or English. Parsing is in `frontend/src/lib/voiceCommand.ts`; the actions run in `SearchPage.tsx` (`handleVoiceFollowUp`) on the results the driver currently sees.

| Command | Action | Needs a tap? |
|---|---|---|
| Find cheaper parking | Sort by price. Lots without a verified or published-estimate price go last and are never treated as cheap | no |
| Find something closer | Sort by walking distance | no |
| Select the first parking lot | Selects the first lot in the current sort order | no |
| What is the price? | Reads the selected lot's price using the same validity rules as the card; says so when no lot is selected | no |
| Navigate there | Shows an "open navigation" link for the selected lot | yes (opening another app is never automatic, and browsers block popups from async voice handlers) |
| Show my bookings | Offers an "open bookings" button | yes (leaving the search page) |
| Booking, paying, cancelling ("book", "pay", "cancel", Hebrew equivalents) | Refused with a message: these are done on screen with explicit confirmation | not available by voice |

Rules:
- Read-only commands run as soon as the recording is transcribed. If the user edits the transcript, a "run" button appears instead, so typing never triggers an action.
- A named place always wins: "cheaper parking near Sarona" is a new search near Sarona, not a re-sort.
- Without results the reply is "search first"; the search context is the current results, sort order and selection on the page.
- Spoken replies use the browser's speech synthesis (`he-IL`), shown as text as well. A mute button (remembered in `localStorage` as `j4p_voice_muted`) appears when the browser supports speech. Whether a Hebrew voice is installed depends on the device and is not verified here.
- One command per recording; chaining ("sort by price and select the first") is not supported.
- Added a price sort option to the results list (`price`), which also works by hand.

## 9. Phase 8: mobile and cloud (as built, and what blocks acceptance)

### What exists
| Item | Where | Status |
|---|---|---|
| Recording in the Expo app (`expo-av`, 20 s cap, cancel, permission errors, local file deleted after upload) | `frontend-mobile/src/lib/useVoiceRecorder.ts` | written; type-checked and bundled with Metro; **never run on a device** |
| Voice panel on the search screen (record, transcribe, editable text, confirm or pick a place) | `frontend-mobile/src/components/VoiceSearchPanel.tsx`, `app/search.tsx`; hidden unless `EXPO_PUBLIC_VOICE_ENABLED=true` | written; same caveat |
| Shared parsing | generated copies in `frontend-mobile/src/lib/voice/` (`npm run sync:voice`); a frontend test fails if they drift from `frontend/src/lib/` | tested |
| Microphone permissions | `app.json`: `expo-av` plugin with a Hebrew usage text, plus `RECORD_AUDIO`; `npx expo config --type introspect` shows `NSMicrophoneUsageDescription` and `android.permission.RECORD_AUDIO` | verified in generated config |
| HTTPS | `src/lib/baseUrl.ts`: release builds refuse any non-https API address, and the address comes from `EXPO_PUBLIC_API_BASE_URL` (the LAN address in `app.json` stays dev-only) | unit-tested |
| Internal builds | `frontend-mobile/eas.json` with `development`, `staging` (internal distribution, voice on) and `production` profiles; no URLs inside | not run (needs an Expo account) |
| AWS staging resources | `infra/aws/just4park-voice-staging.yaml`: private encrypted bucket with 1-day expiry and TLS-only policy, least-privilege access policy, monthly Transcribe budget with email alerts | cfn-lint only; **not deployed, not reviewed against AWS documentation** |

### What blocks "ready for staging acceptance"
1. **Google sign-in is built but not configured or tried.** The app can sign in with Google (see the section below), but it needs Google client IDs that only you can create, and no real Google sign-in has run: the verifier is tested with its own keys, never with a token Google signed.
2. **Mobile follow-up commands are built but not tried on a device** (see "Voice follow-ups on mobile" below).
3. **No device has run any of this.** Test on a physical iPhone and Android phone over cellular (outside the local network) using the checklist in section 7, plus: first-run permission prompt text, recording while a call or alarm interrupts, and the `.m4a` upload being accepted by the backend.
4. **Staging infrastructure is unreviewed.** Before deploying the template, confirm with AWS documentation: Transcribe Hebrew (`he-IL`) batch support, that the caller's S3 read access is enough for the job to read the input, the transcription-job ARN pattern in the policy, and the AWS Budgets region (the resource type is not offered in some regions; the project uses `us-east-1`).
5. **Monitoring is only the budget.** There are no CloudWatch alarms yet because the service emits no voice metrics; add request, failure and latency metrics first, then alarms on error rate and p95 latency. The in-process rate limits are per instance, so staging with several instances needs a shared limiter.
6. **Cost and security settings to confirm:** `VOICE_ENABLED`, `VOICE_STT_PROVIDER`, `VOICE_S3_BUCKET` stay off or empty until you approve; audio and transcripts are never stored by default.

### Unrelated fix included
`query-string` was added to the mobile dependencies: `expo-router` 4.0.22 requires it without declaring it, so a clean `npm install` could not bundle the app, and no internal build would succeed.

### Mobile connected to the real backend (follow-up work)
Done and checked:
- The mobile client uses the web app's prefixes (`/api/users`, `/api/lots`, `/api/assistant`). Search posts the real V2 request and maps the response with the same rules as the web app: an unverified price is never shown, availability is shown only when live, fresh and not stale, and the backend's `current_occupancy.status` shape is handled.
- Login screen and gate (token in SecureStore, sign-out on a rejected token), real profile and logout, lot details from `GET /v1/lots/{id}` merged with the price and travel times from the search, manual and voice destinations both with coordinates from the shared place list.
- Fixtures in `frontend-mobile/src/api/__fixtures__/` are generated from the backend's own pydantic models (`python -m scripts.gen_mobile_contract_fixtures`); a backend test fails if they go stale.
- **Run against the real stack** in a container: Postgres 16 with pgvector, migrations (`alembic upgrade head` and `alembic check` clean), the user, lots and AI services behind the Vite proxy. The mobile client's own code then did: request without token (401), dev-login, profile, V2 search finding a seeded lot (price correctly absent because its tariff is unverified), lot by id, the 404 error code, and a multipart upload to the voice endpoint answering 503 `VOICE_UNAVAILABLE` (voice off). Repeat with `MOBILE_E2E_BASE_URL=<web origin> npm test` in `frontend-mobile` after seeding a lot `e2e-0` near 32.0719,34.7872.
- The whole backend suite also passes against that database: 1479 passed, 8 skipped.

Bookings and appeals tabs (connected afterwards):
- **Bookings** shows the driver's real bookings from `GET /api/marketplace/v1/bookings/mine`, split into active (confirmed, held, quoted, in use, pending) and the rest, with status, payment status, stay time in Israel time and total. A confirmed or running booking has a navigate button. It is read-only: cancelling or changing a booking is done on the website.
- **Appeals** lists the user's appeals from `GET /api/appeals/v1/appeals` (note the path: the service prefix plus `/v1/appeals`) and lets the user photograph or pick a ticket, which is stored through `POST /api/appeals/v1/appeals`. The upload only creates the appeal record; entering details, drafting, approving and sending stay on the website, and the screen says so and that Just4Park does not send the appeal for the user. The old text claiming the ticket is "identified automatically by AI" was removed: extraction is `disabled` by default on the server. Duplicate (409), unsupported type (415), too large (413) and offline each have their own Hebrew message.
- Verified against the real stack: the driver's three seeded bookings (with payments, which the route requires) came back with the real payment status and decimal-string totals; an uploaded JPEG was stored and listed newest first; the same photo again returned `DUPLICATE_APPEAL`; a text file returned 415. `frontend-mobile/src/api/integration.test.ts` repeats this.
- Fixtures for both come from the backend models (`BookingOut`, `AppealSummary`) in `scripts/gen_mobile_contract_fixtures.py`.

Search screen rows (connected afterwards):
- **Current location** asks for location permission, takes a fix (10 s limit, falling back to a position no older than 2 minutes only if the fresh fix times out) and searches near it, labelled with the current-location text. Permission denied, timeout and no fix each have a Hebrew message. Positions that are out of range or exactly (0, 0) are rejected.
- **Pick on map** returns to the map in a pin mode: a tap drops or moves the pin, "אשר יעד" runs the search for it and "בטל" leaves the mode (opening the search again also leaves it). The results sheet is hidden while picking.
- The map screen now says "no public lots found near the destination (the service covers Tel Aviv for now)" after an empty result and "search failed" after an error, instead of repeating "choose a destination". A driver outside Tel Aviv will see the first.
- The pure parts (coordinate checks, timeout, the hand-off parameters between the screens) are unit-tested; the screens themselves (pin dropping, permission prompts) were only type-checked and bundled, never run on a device or simulator.

Saved lots (new backend feature, plus the mobile screens):
- **Why a backend change:** nothing for saving lots existed on the server, although the web lot card already had favorite props that no API fed. Saves are stored on the server so the web app and the mobile app share one list (see "Favorites on the web" below).
- **Backend:** table `saved_lots` (one row per driver and lot, unique pair, both foreign keys cascade on delete), Alembic revision `d4e5f6071829` chained to the previous head, and routes in the user service: `GET /v1/saved-lots` (newest first, with name, position, address and city), `PUT /v1/saved-lots/{lot_id}` (idempotent; 404 for an unknown lot; at most 100 per driver, then 409 `SAVED_LOT_LIMIT`) and `DELETE /v1/saved-lots/{lot_id}` (idempotent). Live availability is not duplicated there; the app opens the normal lot screen for it.
- **Migration:** upgrade, downgrade and re-upgrade were run on a CI-shaped database and `alembic check` reports no drift. It has **not** been applied to any real database; applying it anywhere beyond this session's scratch database needs your approval under `AGENTS.md`.
- **Mobile:** a working bookmark on the lot screen (changes at once, restored if the server refuses, one change per lot at a time), a "saved lots" screen opened from the profile row (list, tap to open, remove), and Hebrew messages for failure and the limit. The 100-lot cap check is not atomic across simultaneous requests, so a burst could save slightly more than 100.
- **Checks:** 11 backend tests on a real database (idempotency, ordering, isolation between drivers, auth, cap, cascade on lot and user delete), the full backend suite (1520 passed), 12 live checks of the mobile client against the real services, and unit tests for the optimistic toggle including rollback. The screens were type-checked and bundled but not run on a device.

Favorites on the web (wired afterwards):
- The "שמור במועדפים" / "הסר ממועדפים" button on search result cards (both the ranked results and the unknown-price alternatives) now works through `savedLotsApi`. The state changes at once and is restored with a message if the server refuses; a limit error has its own message. The set of saved lots is loaded for a signed-in driver; if that load fails every lot looks unsaved, and because saving is idempotent that is safe.
- A "מועדפים" page (`/saved-lots`, linked from the top navigation and the profile menu) lists the lots with a navigation link and a remove button, with loading, empty and error states.
- Wording: the web already called this feature "מועדפים", so the mobile labels were changed to match ("חניות מועדפות"). The mobile profile has a separate "מיקומים שמורים" row for saved places (home and work), a different feature with no mobile screen yet. In the previous change I had pointed that row at the saved-lots screen by mistake; it now has its own "חניות מועדפות" row.
- **Verified in a real browser against the real backend** (no mocks): sign in with the dev login, search near Sarona, save the lot, search again on a fresh page load and see it already saved (the state comes from the server), open the favorites page and see it with a navigation link, remove it, reload and see the empty state. That is `frontend/e2e/saved-lots-real.spec.ts`, opt-in with `E2E_REAL_BACKEND=1` because it needs a running backend and a seeded "Sarona lot". A mocked version (`e2e/saved-lots.spec.ts`, including a failed save) always runs. Unit tests cover the toggle logic with rollback, the page states and the cards; breaking the list load or the rollback fails a test.

Voice follow-ups on mobile (added afterwards):
- **Where:** a mic control on the map screen (with `EXPO_PUBLIC_VOICE_ENABLED=true`) opens the voice panel over the map, because that is where the results and the selection live. The search modal keeps destination voice search and, if a follow-up is spoken there, says to use the map screen.
- **Commands** (same parser as web, Hebrew and English): cheaper (sort by price, unverified prices last), closer (sort by walking distance), select the first lot (the first one in the list as shown; the map moves to it), read the selected lot's price (estimates marked, an unknown price is said to be unknown), navigate there and show my bookings (both shown as a button the user taps), with the reply as text and, when a Hebrew voice is installed, spoken. Booking, paying and cancelling are refused with the on-screen explanation, as on web.
- **Behaviour:** read-only commands run as soon as the recording is transcribed; edited text needs a tap on "בצע". Without results the reply is "search first". The decision logic is a pure function (`src/lib/followUp.ts`), unit-tested with English and Hebrew phrases; breaking its selection rules fails tests.
- **Speech:** `expo-speech` reads replies only if the device lists a Hebrew voice (otherwise text only, and the mute button is hidden, because a non-Hebrew voice reading Hebrew is unintelligible). The mute choice is remembered. Not verified on any device.
- **Also fixed:** the lot card's navigate button in the results list did nothing; it now opens navigation.
- **Not verified:** the panel, speech and map movement were type-checked and bundled for both platforms but never run on a phone or simulator; there is no component test setup in the mobile app.

Saved places on mobile (added afterwards):
- **What it is:** "מיקומים שמורים" are home, work and extra named places, a different feature from saved lots ("מועדפים"). The backend already had it (`/api/users/v1/saved-locations`, used by the web panel); only the mobile screen was missing.
- **Screen** (profile row "מיקומים שמורים"): fixed Home and Work rows (set, replace) and a list of extra places. Tapping a place searches parking near it. A place is added by taking the current position or by picking one of the known places by name, with an editable name; delete asks for confirmation. Setting a taken Home or Work slot replaces it (the server updates the row in place). The name limit (1 to 120) and the position are checked before sending; the server's own checks were also exercised.
- **Search suggestions:** Home, Work and the extra places now come first in the search modal; if they cannot be loaded the list is just shorter.
- **Pin on the map:** the form also has "בחר על המפה", a full-screen map where a tap drops or moves a pin and "אשר מיקום" fills the position (shown as coordinates; an empty name becomes "נקודה שנבחרה על המפה"). Type-checked and bundled only, never run on a device.
- **Editing:** an extra place has an "ערוך" button that opens the form filled in; saving changes name, address and position in place (same id, slot unchanged). Home and Work are replaced with "החלף" as before. Checked live: edit keeps the id and a blank name is refused (422).
- **Street address:** a place picked by current position or by pin first shows its coordinates, then the phone's own geocoder (`expo-location`, 5 s limit) may replace them with "street number, city". If the geocoder fails or finds no street the coordinates stay. The geocoder runs on the phone and may contact Apple or Google. Only the formatting is unit-tested; the geocoder was never run on a device.
- **Not built:** nothing further for saved places.
- **Checks:** 16 new unit tests (adapter against a fixture generated from the backend `SavedLocationOut` model, validation, request body, the Home/Work/extra split, client paths) and 2 live checks against the real services: set home, replace it and get the same id back, add an extra place, delete it, a repeat delete answers 404, and an unknown slot, an impossible position and a blank name each answer 422. The screen itself was type-checked and bundled for both platforms but not run on a device.

Still not connected: Google sign-in on a real device, appeal editing, drafting and sending, booking changes, and any real device run. Booking titles show the stay time only (the listing name needs one extra request per booking, not made).

### Google sign-in on mobile (as built)
Flow: the app opens Google's sign-in (`expo-auth-session`, code flow with PKCE, with a random nonce), receives an ID token, and sends it with the nonce to `POST /api/users/auth/google/id-token`. The backend checks the token and returns the same access token the web login does. Nothing secret is in the app.

Backend checks (`services/user_service/services/google_id_token.py`): RS256 signature against Google's published keys (cached, refreshed at most once a minute), audience in `GOOGLE_MOBILE_CLIENT_IDS`, issuer Google, not expired (60 s skew), email verified, nonce equal to the one the app sent. Accounts are matched on the Google subject, exactly like the web callback, so a person who signs in on web and mobile gets one account. With `GOOGLE_MOBILE_CLIENT_IDS` empty the endpoint answers 503.

What was verified: 22 unit tests with generated keys (including wrong audience, issuer, expiry, unverified email, nonce mismatch, a forged signature, `none` and HS256 tokens, and the key-refresh limit), 8 endpoint tests on a real database, the unchanged web callback tests, and parsing of Google's real published keys. What was **not** verified: a real Google sign-in on a device, the redirect handling on iOS and Android, and Google console configuration.

Steps for you (the screens and names in Google Cloud may differ from this description):
1. In Google Cloud, configure the OAuth consent screen (scopes `openid`, `email`, `profile`).
2. Create an **iOS** OAuth client for bundle ID `com.just4park.app` and an **Android** OAuth client for package `com.just4park.app` with the SHA-1 of the key that signs the build (for EAS builds, see `eas credentials`). A Web client is only needed for Expo web.
3. Set on the backend: `GOOGLE_MOBILE_CLIENT_IDS=<ios client id>,<android client id>`, and allow outbound HTTPS to `www.googleapis.com` (it fetches Google's signing keys).
4. Set at build time: `EXPO_PUBLIC_GOOGLE_IOS_CLIENT_ID`, `EXPO_PUBLIC_GOOGLE_ANDROID_CLIENT_ID` and an https `EXPO_PUBLIC_API_BASE_URL` (for example as EAS environment variables on the `staging` profile). `app.config.js` registers the iOS redirect scheme from the iOS client ID.
5. Test on a physical device with a staging build. Expo Go cannot be used: it does not own the app's bundle ID or redirect scheme.

Known limits: one nonce per mounted login screen (not per tap); a Google account whose email changes keeps its account (matched on subject) and the stored email is updated.

