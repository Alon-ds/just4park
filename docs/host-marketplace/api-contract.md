# API contract proposal

Current routes: `/v1/listings` create, mine, search, detail, update, and host bookings; `/v1/quotes` create/detail; `/v1/bookings` create, mine, cancel. Existing schemas live in `services/shared/schemas`. New routes should use the same FastAPI error envelope and authenticated database user; role checks and ownership checks belong on the server.

Proposed versioned additions: host onboarding and verification status; listing draft/detail/media/publish; calendar availability and blocks; conversations/messages; booking requests; offers; explicit host approval/rejection; hold status; payment attempt status; driver and host reservation views. Mutating endpoints accept idempotency keys and return stable IDs, state/version, and server timestamps. Pagination uses a stable `(created_at, id)` cursor. Public listing responses omit exact access instructions, documents, and private contact details.

Approval takes a request ID and expected version. The server locks the request, listing and driver serialization scope, rechecks verification, price acceptance, access windows, conflicts and expiry, then creates a bounded hold in one transaction. A stale version returns 409. Payment success is accepted only through a verified provider event and committed with booking confirmation and an outbox event. No route may set paid based solely on a client response.

Compatibility: existing direct quote/booking routes remain available to current local tests until the replacement is ready, then are production-gated and deprecated. Their mere presence is not evidence that the new manual approval contract is enforced.
