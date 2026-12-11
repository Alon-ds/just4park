# Agent 2 integration contract — Appeals V10.0 RC1

**This is a compatibility handoff, not an application change.** The actual validator in `services/appeals_service/services/drafting.py` and the output `StructuredDraftOutput` remain authoritative. This contract is checked against that source. Do not activate the proposed V1.0 prompt without Agent 2's code review and versioning.

## Service-supplied model context observed in current checkout

At the current call site, the model receives JSON fields: `prompt_version`, `notice_classification`, `procedure_status`, `confirmed_ticket_facts`, `selected_grounds`, `original_user_narrative`, `questionnaire_answers`, `confirmed_evidence_descriptions`, `approved_legal_sources`, `revision_instruction`, `current_draft_for_style_only`, and `output_contract` (the Pydantic generated schema). Facts are keyed stable IDs such as `ticket.<field>`, `user.narrative`, `answer.<key>`, and `evidence.description.<n>`. Source values expose URL, jurisdiction, category, effective interval, section and verified text.

The exact endpoint-level HTTP request schema for generating an appeal is owned by the API service and existing frontend. This handoff does not invent or change it. Agent 2 should use the live endpoint request/response schemas from the service and preserve its authorization, persistence, draft-history and approval behavior.

## Output contract

The exact field definitions and bounds are reproduced in [appeals-output.schema.json](schemas/appeals-output.schema.json). Output top level is closed to extra fields. Each `claims[]` row must include `text`, `kind`, `supporting_fact_ids`, `supporting_source_ids`, and `source_quotes`; each quote identifies exactly one supplied fact or source and gives exact text. `body` must equal the concatenation of claim text values under the current validator's whitespace normalization. Top-level IDs must exactly equal the union of IDs referenced by claims. No unrecognized `status`, `deadline`, `questions`, `selected_arguments`, or `procedure_status` output keys are permitted. Convey uncertainty through `warnings`, `missing_information`, and `conflicts`.

### Valid output example

```json
{
  "body": "לפי דבריי, הפעלתי חניה לרכב באזור המצוין באישור. אבקש להשוות את האישור לפרטי ההודעה.",
  "claims": [
    {"text":"לפי דבריי, הפעלתי חניה לרכב באזור המצוין באישור.","kind":"fact","supporting_fact_ids":["user.narrative"],"supporting_source_ids":[],"source_quotes":[{"fact_id":"user.narrative","source_id":null,"quote":"הפעלתי חניה לרכב באזור המצוין באישור"}]},
    {"text":"אבקש להשוות את האישור לפרטי ההודעה.","kind":"request","supporting_fact_ids":["evidence.description.1"],"supporting_source_ids":[],"source_quotes":[{"fact_id":"evidence.description.1","source_id":null,"quote":"אישור הפעלת חניה"}]}
  ],
  "supporting_fact_ids":["user.narrative","evidence.description.1"],
  "legal_source_ids":[],
  "missing_information":[],
  "conflicts":[],
  "warnings":["לא צורף מקור משפטי מאושר; הנוסח מציג בקשה עובדתית בלבד."],
  "requires_user_confirmation":true
}
```

The service must actually supply both fact IDs and exact spans in the example context before using this output. A `source_quote` is not validated merely because it sounds plausible.

### Invalid output example

```json
{
  "status":"draft_ready",
  "body":"הדוח בטל לפי סעיף 229.",
  "claims":[{"text":"הדוח בטל לפי סעיף 229.","kind":"legal","supporting_fact_ids":[],"supporting_source_ids":[],"source_quotes":[]}],
  "supporting_fact_ids":[],"legal_source_ids":[],"missing_information":[],"conflicts":[],"warnings":[],"requires_user_confirmation":false
}
```

Invalid because it adds `status`, makes a legal conclusion without an approved source/span, and asserts an outcome the input cannot establish. It also may violate current minimum body/claim source validation. Never auto-repair by inventing citations.

## Input and classification data that must be confirmed

Before selecting an appeal route, the integration should make available: full notice title/type, issuer and municipality, notice number, offense code and exact wording, amount, cited rule, vehicle category, event date/time/location, issue date, actual service/receipt date with provenance, any filings/rejections and their service dates, user narrative, evidence metadata/content spans, and approved source applicability metadata. Missing values remain unknown. Do not derive service date from event or issue date.

## Material incompatibilities / Agent 2 decisions

1. Current prompt version constant is `israeli-parking-legal-agent-v0.1-adapted-1` and runtime path resolves to `services/appeals_service/legal_agent/runtime/legal-drafting-v0.1.md`; the V1.0 candidate is not wired.
2. Current `build_drafting_input` calls the legal registry with `on_date=today`, not the ticket event date. It filters to approved records and categories, but event-date applicability must not be claimed until Agent 2 changes/reviews this logic.
3. Current classifier uses authority and violation reason and returns parking vs scooter; it does not classify new administrative notice categories. The V10 prompt requires route uncertainty; the current `procedure_status` is hard-coded `unverified`.
4. The model payload as inspected does not separately provide full notice title, issue date, service/receipt date, prior filing history, or source-version lineage. Some may exist elsewhere in fields, but are not explicitly packaged as trusted procedure metadata at this call site. Agent 2 must trace and confirm before claiming these are available.
5. V9 proposed output schema (`status`, `draft_body`, `selected_arguments`, `procedure_status`, `fact_ids/source_ids`) does not match current contract. V10 uses current names and bounds.
6. The existing validator checks schema, IDs, quotes, lexical support, some numeric claims, and body/claims equality. It does not establish legal entailment, complete Hebrew quote equivalence, route correctness, procedural date correctness, actual source authority, or privacy safety as a full legal proof.
7. `requires_user_confirmation` and exact latest draft hash must stay connected to existing persistence/approval workflow. Model output cannot authorize external submission.

## Fail-closed behavior

Malformed JSON, unknown IDs, unapproved source, unsupported statutory citation, quote/reference mismatch, unsupported number, body/claim mismatch, unresolved essential classification/date, or privacy concern: reject the candidate or fall back to factual request/clarifying question under service policy. Do not fabricate a replacement. Do not activate a source or send a notice from this contract.
