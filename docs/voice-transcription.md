# Voice transcription (Phase 3)

Endpoint: `POST /api/assistant/v1/voice/transcriptions` (ai-service, port 8004; the existing
`/api/assistant` nginx and Vite routes already cover it, so no routing change is needed).

Request: `multipart/form-data` with `audio` (file) and `language` (`he-IL` default, or `en-US`).
Response: `{request_id, transcript, language}`. Errors use the shared envelope; the 503 code is
`VOICE_TRANSCRIPTION_UNAVAILABLE` with a Hebrew message, and `details.request_id` is included.

## Behaviour
- Requires a logged-in user (no guest access). Shares the AI rate limit (20/min per IP, non-dev).
- Allowed MIME: webm, ogg, mp4, mpeg, wav. Max size `VOICE_MAX_AUDIO_BYTES` (default 2 MB).
- Provider call is bounded by `VOICE_TIMEOUT_SECONDS` (default 15).
- Audio is held in memory only: no temp files, nothing stored. Audio and transcripts are never logged.
- Duration is not validated server-side (needs decoding); the client caps recording at 20 s and the byte limit bounds it.

## Switches
- `VOICE_TRANSCRIPTION_ENABLED` (default `false`) is the feature flag and kill switch.
- `VOICE_PROVIDER` (default `disabled`). **No provider is wired in**: `get_transcriber()` in
  `services/ai_service/routes/voice.py` returns a stub that fails, so the endpoint answers 503 until a
  `Transcriber` (see `services/ai_service/voice/provider.py`) is implemented and approved.

## Decisions needed before enabling paid transcription
Provider, region, pricing assumptions, data retention terms, and credential storage (outside Git).
