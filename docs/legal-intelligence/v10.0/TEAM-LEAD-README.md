# V10.0 RC1 — team lead handover for Shpitzer

**Release designation:** engineering handover candidate. Not production-ready and not legally approved.

## What was built and why

V10 consolidates the Legal Agent's existing research into a reviewable handover for ordinary Tel Aviv-Yafo passenger-car parking notices. It closes documentation and interface gaps, records what the repository actually contains, adds a proposed prompt aligned with the existing Appeals response model, and packages integrity checks and counsel decisions. It does not replace Agent 2's runtime work.

## Scope and capabilities

The current supported research scope is ordinary municipal passenger-car parking notice drafting in Hebrew, with user review. Safe behavior includes fact/source separation, issue spotting, factual reconsideration language, surfacing conflicts and missing evidence, and abstaining from unknown route/code/legal claims. Unsupported categories and legal limitations are listed in `KNOWN-LIMITATIONS.md`.

## Architecture and skill

- Project-owned skill: `.agents/skills/israeli-parking-legal-agent/SKILL.md` (V1.0 RC), model-independent.
- Immutable research packages: V8.2, V9, V9.2 remain preserved.
- V10 legal source registry: `consolidated-source-registry.json`, with version/status/hash fields and no approved or active sources.
- V10 argument library: 42 categorized issue records. This is not 42 validated legal grounds.
- Case library: two full decision texts, two incomplete transcript leads and two Ombudsman records; record classes remain separate.
- Runtime candidate prompt: `legal-drafting-v1.0.md`, proposed only; not activated.
- References: 20 authored synthetic Hebrew examples, not Sonnet output.
- Evaluation: existing 100 V9 fixtures reused and split for handling only; no new scenarios, no score and no model calls.

## How legal knowledge is managed

Use primary exact-version sources, preserve source bytes and hashes, retain effective dates and authority, and fail closed unless qualified Israeli counsel approves an exact source/proposition. Research verification is not legal approval. Dynamic procedures need dated capture. See `source-inventory.md`, `LEGAL-REVIEW-REQUIRED.md`, and `consolidated-source-registry.json`.

## Runtime prompt and Appeals integration

Agent 2 owns activation. V10 prompt uses the actual current `StructuredDraftOutput` keys and bounds. The current service reads runtime V0.1 and sets prompt version `israeli-parking-legal-agent-v0.1-adapted-1`; V1.0 is not connected. The observed service call site sends a two-class parking/scooter classification, sets `procedure_status=unverified`, and selects legal registry sources using `today`. It does not explicitly package all notice/service date fields needed by V1.0 route/deadline logic. Full incompatibilities are documented in `INTEGRATION-CONTRACT.md`. Do not change or assume runtime behavior from the proposal.

## What was verified

- Branch `devloper`, repository root `/Users/alon/just4park`.
- V9 evaluation inventory: 100 unique records, 80 dev and 20 heldout; summary-only fixtures.
- V9.2 catalog: 42 unique entries; nine retained PDFs.
- Exact Tel Aviv notice-code mappings: zero. No counsel-approved or active sources.
- Offline JSON/JSONL/schema/reference/hash checks are reported in `ACCEPTANCE-REPORT.md`.
- Application tests, live model, live municipal procedure validation and counsel legal approval were not performed.

## Handover decisions required

1. Agent 2 reviews `INTEGRATION-CONTRACT.md`, confirms the actual endpoint contract and decides what date/route/source-version metadata is available or needs implementation.
2. Qualified Israeli counsel completes `LEGAL-REVIEW-REQUIRED.md`, starting with route transition, current bylaws/statutes and code/fine schedules.
3. Team lead decides whether the engineering handover is accepted with legal/live model gates still blocked.
4. Only after Agent 2 implements/reviews integration may a frozen prompt be evaluated independently on the held-out fixtures and actual additional legal review data.

## Running offline checks

From repository root: `python3 docs/legal-intelligence/v10.0/scripts/validate_package.py`. This validates artifacts only. It is not an application test, legal opinion, model score or activation command.
