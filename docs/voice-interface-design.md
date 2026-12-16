# Voice interface: technical design and API contract (Phase 1)

Status: Phases 1-5 implemented behind flags (`VITE_VOICE_ENABLED`, `VOICE_ENABLED`). The Amazon Transcribe provider is tested only against fakes; it has not run against real AWS.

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
