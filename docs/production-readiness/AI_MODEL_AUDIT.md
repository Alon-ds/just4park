# AI Agent Audit

Scope: `services/ai_service/` (LangGraph agent, RAG, tools). LLM responses were **not** exercised live (no API key; mocked transports in tests). Prompt-injection behaviour against a real model is **NOT VERIFIED**.

| ID | Topic | Finding | Sev | Status |
|---|---|---|---|---|
| AI-01 | Unbounded loops | `recursion_limit = MAX_GRAPH_STEPS = 16`, per-tool `asyncio.wait_for` 30s, stop after 3 consecutive error rounds, dangling tool replies repaired (`graph.py:27-29,270`). | - | VERIFIED (READ) |
| AI-02 | Tool authorization | Tools take the caller's bearer from `AgentContext`, never from LLM arguments; downstream services enforce authz. IDs validated (`_safe_lot_id`, `_parse_uuid`). | - | VERIFIED (READ) |
| AI-03 | Token budget | `ChatAnthropic(...)` is built without `max_tokens`; output length rides on library default. Request body capped at 2000 chars, history window 20 messages, but no per-user daily token/cost budget. Only the per-IP 20/min limit exists. | P2 | OPEN |
| AI-04 | Cross-user isolation | Checkpoint thread id includes `user_id`; a guessed `conversation_id` cannot read another user's history. | - | VERIFIED (READ) |
| AI-05 | Financial safeguards | Booking tool returns a `pending_action: confirm_booking` for UI confirmation; no POST to `/v1/bookings` from the agent. Autonomous booking explicitly a non-goal. | - | VERIFIED (READ) |
| AI-06 | RAG poisoning | Corpus is repo files under `docs/rag` indexed at deploy (`rag-indexer`), not user-writable at runtime. Poisoning requires repo write access (PR review is the control). Retrieved text goes into the prompt as context; sources are cited. No content-sanitisation step. | P3 | accepted |
| AI-07 | Prompt injection via tool data | Listing titles/descriptions (host-controlled) and RAG text reach the LLM. The agent cannot take irreversible actions (AI-05), so impact is limited to misleading answers. | P3 | accepted |
| AI-08 | Conversation state | `InMemorySaver`, 500-thread LRU, lost on restart, not shared across replicas. | P2 | OPEN (ARC-04) |
| AI-09 | Failure mode | Any agent exception -> 503 `AI_UNAVAILABLE` with fallback message; missing API key -> 503. Langfuse failures are swallowed. | - | VERIFIED (READ) |
| AI-10 | Appeals extraction | Vision extraction output is shown to the user for review; submission is manual (matches the repo's manual-appeal privacy boundary). | - | READ |
