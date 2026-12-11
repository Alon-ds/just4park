# V9.0 Legal Intelligence Gap Analysis

**Snapshot:** 2026-12-12 (Asia/Jerusalem)  
**Disposition:** research and design handoff only. This document does not approve legal rules or activate a legal agent.

## Scope and evidence boundary

This pass covers Tel Aviv-Yafo municipal parking notices for ordinary motor vehicles, including the distinction from administrative traffic notices. It does not establish the validity of an individual notice, completeness of the public case-law corpus, or readiness for production. Primary-source findings and limits are recorded in [statutory-source-notes.md](statutory-source-notes.md); the one full decision found and the search limits are in [case-law-research-notes.md](case-law-research-notes.md).

## Existing implementation inspected

- [legal_registry.py](../../../services/appeals_service/services/legal_registry.py) contains 8 source records, all `pending_legal_review`; `active_records()` returns only `approved` records. However, missing `effective_from` and `effective_to` are treated as unbounded. Proposed policy: activation must require an explicit effective interval or an explicit legal-review determination that the rule is date-independent, plus notice category, jurisdiction, exact provision, version/hash, reviewer, and approval record.
- [rules.py](../../../services/appeals_service/services/rules.py) exposes 17 ground keys. `check_deadline()` intentionally returns `None`; retain that fail-closed behavior until notice route, service date and applicable law are resolved.
- [drafting.py](../../../services/appeals_service/services/drafting.py) already asks structured follow-up questions and constrains outputs to supplied claims/sources. This is not legal entailment verification: references and lexical quote checks do not prove that a proposition follows from a source. Keep any proposed evaluator independent from the model.
- [legal-drafting-v0.1.md](../../../services/appeals_service/legal_agent/runtime/legal-drafting-v0.1.md) expects structured case facts, ticket allegations, evidence metadata, procedure metadata and approved excerpts. The actual appeal data path should be checked by Agent 2 before claiming that all those distinctions are represented end-to-end.
- `docs/rag/legal/shared-parking-israel.md` is about shared/residential parking property issues, not a verified municipal-ticket research corpus. No verified legal-case retrieval path or legal hybrid retrieval configuration was located in the code and documents reviewed for this pass. This is a bounded repository search result, not proof that no such system exists elsewhere.
- Existing evaluation reference calls for 50 verified judicial decisions “if available” and 100 synthetic cases. This pass found 1 full official relevant judgment, with 0 full decisions located for the other issue categories. Never fill the gap with invented cases or summaries.

## Findings by requested dimension

| Dimension | Evidence / current state | V9 gap and acceptance condition |
|---|---|---|
| Current-law source coverage | The municipal consolidated bylaw, live city procedures, selected Knesset records, government guidance, and one full official judgment were inspected; see source notes. | Obtain event-date official gazette texts and amendments, exact offense schedule/code, notice specimen, commencement orders, and qualified review. Do not activate law from a landing page or municipal summary alone. |
| Amendment history | At least the 2020 and 2024 city council amendment materials were found. The public consolidated bylaw is not a complete gazette history. | Reconcile all signed/published amendments, approvals, effective dates and transitional rules into immutable versions. |
| Deadlines and routing | Live Tel Aviv procedure distinguishes ordinary parking fine notices from administrative traffic notices and gives different routes. | Require the actual notice title/form, issuer, offense code, amount, event/issue/receipt dates and transition rule. Block deadline calculation if any decisive field is missing or conflicting. |
| Case law | One full official Herzelia judgment; mixed outcome and fact-specific. Its cited cases are leads only. | Authorized access to a wider case corpus is unresolved. Verify each full decision, procedural history, outcome, weight and later treatment. No 50-case completeness claim. |
| Argument library | 17 user-facing ground keys currently exist in deterministic rules. | Turn each into conditional issue spotting with necessary facts, evidence, counterarguments, disconfirming facts and safe wording. A selectable ground is not a legally supported defense. |
| Fact provenance | Prompt describes distinct facts, allegations and evidence; service fields and extraction flow need an end-to-end trace. | Preserve `ticket_allegation`, `user_statement`, `document_observation`, `verified_fact`, and `legal_rule` as distinct typed records with provenance. A user's confirmation that OCR is accurate confirms the notice text, not that the alleged conduct occurred. |
| Retrieval | The registry is an 8-record catalog, not a searchable/versioned corpus. Pending records are excluded. | Versioned immutable originals, parsed text, provision-level chunks, exact-citation lookup, lexical+semantic retrieval, date/category filters, stale/superseded exclusion, provenance and access controls. |
| Grounding | Structured claims and references exist, but no legal entailment model/independent human approval evidence was found. | Validate each claim against exact provision and source span; detect quote mismatch, scope mismatch, category/date mismatch and missing counterargument. Human legal review remains release gate. |
| Privacy | Current policy separates public knowledge from private case files. | Define PII redaction, no case-outcome training, tenant isolation, retention, access logging and test-data segregation in the data contract. |
| Evaluation | Rubric and 100-case aspiration exist. | Build 100 synthetic, explicitly synthetic scenarios; hold out a sealed subset; score all rubric dimensions and hard failures; no real personal notices or cases used as generated test facts. |
| Operations | No V9 runtime activation or live system validation performed. | Agent 2 must confirm authorized corpus storage/indexing, source refresh owner, legal reviewer, access path, and safe rollback before implementation; test only in approved isolated environment. |

## Status by deliverable

- **GREEN — repository audit and source-gap map:** completed for inspected scope; citations and limits are explicit.
- **GREEN — decision access finding:** 1 full decision; no unsupported quota claim.
- **AMBER — primary statute and amendment inventory:** substantial but incomplete; official gazette history, current consolidated texts, commencement orders and offense mapping unresolved.
- **AMBER — argument library and evaluation:** candidate package is proposed, not legally approved or runtime-ready.
- **RED — live legal-agent activation / production use:** not ready. No counsel-approved source set, no complete temporal law mapping, no adequate verified case corpus, and no production acceptance evidence.

## Release blockers (must all pass)

1. Israeli traffic-law counsel approves each source, proposition, category, jurisdiction and effective interval.
2. Official publication and amendment lineage are obtained for every cited rule, and hashes match the retained originals.
3. Notice classification and date-aware deadline behavior are verified against real notice templates for each supported category; unknowns fail closed.
4. Legal source retrieval supports exact citation and exact text-span evidence, with superseded material excluded by default.
5. Independent evaluation passes the rubric and all hard gates with zero unsupported critical claims; no aggregate score can offset a hard failure.
6. A municipal prosecutor/legal reviewer reviews the sample drafts and counterarguments. Reviewer comments and dispositions are recorded.
7. Agent 2 verifies contract, storage/index, privacy boundary, isolated end-to-end tests, rollback, and source refresh ownership.
8. Owner separately approves any runtime integration, paid feature, external publication, AWS change or deployment.

## Sources

- [V9 statutory source notes](statutory-source-notes.md)
- [V9 case-law research notes](case-law-research-notes.md)
- [Project source policy](../../../.agents/skills/israeli-parking-legal-agent/references/source-policy.md)
- [Project evaluation criteria](../../../.agents/skills/israeli-parking-legal-agent/references/evaluation.md)
- [Project legal agent skill](../../../.agents/skills/israeli-parking-legal-agent/SKILL.md)
