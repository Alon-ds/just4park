# Legal research corpus and retrieval contract (proposal)

**Status:** Design only. No bucket, index, runtime, AWS, IAM, paid service or private database change is authorized or performed by this artifact.

## Data boundaries

1. **Public legal corpus:** official statutes, gazette amendments, municipal bylaws, official procedure pages, and full judgments obtained through an authorized channel. Separate source class, authority, and license/access basis.
2. **Private case workspace:** user notices, PII, submitted evidence and drafts. Tenant/case partitioned and access-controlled; never copied into the public corpus or public retrieval index.
3. **Synthetic evaluation corpus:** fabricated cases clearly marked synthetic; no real plate, name, ticket number, address or identifiable case narrative.

Never train on private-case outcomes unless explicit permission and an approved privacy/legal protocol exist. Redact before model processing where feasible; preserve a separate encrypted original only as needed to serve the case. Define retention and deletion against the product's approved policy.

## Source lifecycle

`discovered -> retrieved -> parsed -> verified -> approved -> active -> superseded/withdrawn`

Every transition is an auditable event with actor, timestamp, prior status, decision reason, source version/hash and reviewer. Only `active` sources can be retrieved for legal propositions. `verified` means the document/content was inspected, not that it is legally applicable. A changed document creates a new immutable version and returns to review; never silently overwrite or auto-activate.

## Minimum source manifest

Required fields: `source_id`, official title in source language, issuer, source class, jurisdiction, notice categories/offense codes, exact provision or document span, canonical URL, retrieval URL, retrieval timestamp, original MIME type, byte length, SHA-256 of retained original bytes, publication date, effective-from/to (explicitly unknown when unresolved), version/parent/supersedes links, access/license basis, parser/version, OCR confidence where applicable, review status, reviewer identity/qualification, legal applicability note, and approval timestamp. Null effective dates mean unresolved and must not be interpreted as unbounded.

## Retrieval and citation behavior

- Keep original files immutable; parsed text and chunks are derived artifacts linked to original hash and parser version.
- Chunk by legal provision, subsection, schedule item or coherent judgment section. Do not split a qualification from the rule it limits. Store page/paragraph and exact source span for citation.
- Use exact identifier lookup for statute, bylaw, provision, docket, offense code, date and authority; combine with Hebrew-aware lexical search and semantic similarity for issue discovery. Semantic similarity alone never establishes applicability.
- Apply mandatory filters before ranking: approval status, jurisdiction, notice category, offense code when known, event date/effective interval, issuing authority and supersession state. If a critical filter is unknown, retrieve only for internal research and do not cite as controlling.
- Rank candidates by exact provision/code match, temporal/jurisdiction fit, authority and issue relevance. Return counter-authorities and adverse holdings alongside supportive ones.
- The generator receives source text with stable IDs and exact spans. Every legal proposition must cite span IDs; a separate validator checks quote fidelity, temporal/category match and whether the quoted span actually supports the proposition. Human review remains necessary.
- A source not found is not proof the source does not exist. Explain search scope and retrieval limitations.

## Suggested chunk record

```json
{
  "chunk_id": "source-id:v3:section-6a:p2",
  "source_id": "source-id",
  "source_sha256": "hex-of-original-bytes",
  "text_sha256": "hex-of-normalized-text",
  "text": "Exact normalized passage; preserve source-language spelling",
  "page_or_paragraph": "page 4, §6(a)",
  "provision": "6(a)",
  "jurisdiction": ["Israel", "Tel Aviv-Yafo"],
  "notice_categories": ["ordinary_municipal_parking_notice"],
  "offense_codes": [],
  "effective_from": null,
  "effective_to": null,
  "review_status": "pending_legal_review",
  "authority_level": "local_bylaw",
  "superseded": false,
  "parser_version": "parser-name:version"
}
```

## Operational acceptance

Before implementation, Agent 2 should document existing authorized object storage and index, owner and credentials boundary, data retention, source refresh process, deletion path, index rebuild and rollback. Do not create paid calls or resources by default. Prove end-to-end retrieval against synthetic data in an isolated approved environment; report mocks separately from live service behavior.
