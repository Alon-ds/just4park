# Agent 2 implementation handoff — V9 research package

Agent 1's V9 deliverables are a research/design package. No runtime, schema, frontend, API, AWS or deployment changes were made by this work.

## Repository integration points inspected

- Runtime source catalog: `services/appeals_service/services/legal_registry.py` (8 pending records, approved-only retrieval, null effective dates currently act as unbounded).
- Date behavior: `services/appeals_service/services/rules.py` (`check_deadline()` returns `None`; retain fail-closed behavior).
- Ground taxonomy: same `rules.py`, 17 current selectable keys, captured in [argument-library-proposed.md](argument-library-proposed.md).
- Draft construction and validation: `services/appeals_service/services/drafting.py`.
- Existing runtime prompt: `services/appeals_service/legal_agent/runtime/legal-drafting-v0.1.md`; untouched.
- Proposed prompt v0.2: [legal-drafting-v0.2-proposed.md](legal-drafting-v0.2-proposed.md); not installed.
- Candidate corpus contract: [rag-data-contract.md](rag-data-contract.md); no resources provisioned.

## Contract questions to resolve before code work

1. What exact fields distinguish notice allegation, user statement, OCR/document observation, verified fact, legal source and reviewer-confirmed proposition across extraction, persistence, prompt and API response?
2. Which notice form fields reliably determine category, legal basis, offense code, issuer, amount, issue date, service date and current route? What happens on OCR uncertainty or conflicting fields?
3. Will schema additions be backward compatible and versioned? Existing clients must not misinterpret missing values as facts or as unlimited deadlines.
4. How are source approval and effective intervals represented? Recommend explicit `unknown` rather than null-as-unbounded, immutable source hashes, reviewer approval events and supersession links.
5. What exact output hash is approved by the user, and how are edits/regeneration invalidating prior approvals?
6. What authorized store/index already exists for public sources and private cases? Confirm access rights and retention before any integration.
7. What isolation/test path and acceptance evidence will demonstrate that test data cannot reach production users or private case records?

## Legal readiness dependencies

- Current signed official texts, amendments and commencement instruments are incomplete; see `statutory-source-notes.md`.
- Only one full official decision was verified in this pass; 50 decisions cannot be claimed.
- Legal corpus has no counsel-approved active records in this package.
- Synthetic evaluation set and reviewer sign-off are required before any live legal claim or output.

## Suggested implementation order after separate approval

1. Agree data contract and migration plan with Agent 2.
2. Obtain and hash official source originals; resolve amendment lineage and scope with counsel.
3. Implement source lifecycle and conservative category/date filters behind feature flag.
4. Add synthetic tests and independent source-span validator; preserve a factual-only path when no legal source is active.
5. Have counsel review examples and hard-fail cases; verify isolated end-to-end behavior.
6. Ask owner to review the concrete diff before any runtime activation or deployment.
