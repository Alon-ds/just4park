# STRIDE Threat Model

Assets: user accounts/JWTs, bookings and payments, appeal ticket images (PII), lot occupancy data integrity, LLM/API keys, Postgres.
Trust boundaries: Internet -> nginx -> localhost services; services -> Postgres; services -> external APIs (GIS, Anthropic, Bedrock, Google); cv-edge -> public-lots (internal key).

| Cat | Threat | Existing control (evidence) | Gap | Ref |
|---|---|---|---|---|
| Spoofing | Forged JWT | HS256 pinned, exp required, secret guard (`shared/auth.py`) | Short secrets were accepted | SEC-01 fixed |
| Spoofing | Fake gate events | `X-Internal-Key` constant-time (`routes/lots.py:62`), operator must be assigned | Single shared static key, no rotation | RISK-09 |
| Spoofing | Dev login in prod | 404 outside `ENV=dev`, tested | none found | - |
| Tampering | Double-booking | Postgres exclusion constraint `BOOKING_NO_OVERLAP` + listing row lock + idempotency key | none found | - |
| Tampering | Occupancy count manipulation | Operator-only config, clamped counter, event-id idempotency | Camera tamper out of scope | - |
| Repudiation | No audit trail for host role grants, approvals, bookings cancel | DB timestamps only | No security audit log | RISK-12 |
| Info disclosure | Appeal PII | Fernet at rest, owner checks, purge timer (`just4park-appeals-purge.timer`) | Key rotation not designed; filesystem local to one host | RISK-10 |
| Info disclosure | Cross-user agent context | Thread id = `user_id:conversation_id` | In-memory only | ARC-04 |
| Info disclosure | Token theft via XSS | No `dangerouslySetInnerHTML` found in `frontend/src` | Token in localStorage | SEC-03 |
| DoS | API flooding | Per-IP in-memory limiter, AI 20/min, navigation 10/min | Per-process; not shared across replicas | SEC-04 |
| DoS | Large uploads | Appeals 10 MB service cap + nginx 11m; CV 100 MB host-only | No total disk quota for CV videos | RISK-13 |
| DoS | LLM cost abuse | AI limiter, `recursion_limit=16`, tool timeout 30s, 3 consecutive error stop, history window 20 | No `max_tokens`, no per-user daily budget | AI-03 |
| Elevation | Self-service host | `become-host` is open to any user | Host role alone does not grant lot control; but grants listing creation and CV demo access | RISK-14 |
| Elevation | Agent books autonomously | `create_hold` returns only `pending_action`; UI must confirm (`tools.py:421-431`) | none found | - |
