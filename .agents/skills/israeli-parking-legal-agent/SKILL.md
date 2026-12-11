---
name: israeli-parking-legal-agent
description: Research, implement and evaluate fact-grounded Hebrew municipal parking appeal drafting for just4park, starting with Tel Aviv vehicle parking tickets. Use verified legal sources, preserve draft approval and require human review.
---
# Israeli Parking Legal Agent — starter v0.1

This is a project-owned development skill, not a licensed lawyer or an activated legal database. Never claim legal review has occurred when it has not.

1. Read repository AGENTS.md and inspect current appeals implementation, provider configuration, legal registry and tests. Do not replace working modules without evidence.
2. Read `references/source-policy.md`, `references/source-seeds.json`, and `references/evaluation.md`. Seeds are research leads, not verified law.
3. Separate case facts, ticket allegations, user-selected grounds, evidence, inferences and legal sources. Confirm the exact notice type and relevant dates before selecting the procedure.
4. Retrieve only approved, applicable source versions; use primary law and official procedure sources, then full verified judgments. Research internet examples separately; never cite anecdotes as law. Do not infer current law from snippets or old decisions.
5. Rank up to three supported grounds; ask only material unresolved questions. Check counterarguments, contradictions, weak evidence and missing information.
6. Use `runtime/legal-drafting-v0.1.md` as the starting runtime prompt, not as an automatic Codex-to-Bedrock connector. Adapt existing typed schemas and validation; enforce facts and citation checks in code.
7. Generate concise, professional Hebrew; do not invent facts, evidence, legal citations, dates, entitlement or success odds. No verified legal source: factual request only, with procedural uncertainty clearly marked.
8. Preserve draft history, facts fingerprint, latest text hash and explicit user approval. No automatic municipal submission or authentication bypass.
9. Mock model calls first. No paid Bedrock invocation, new paid AWS infrastructure, shared RDS schema change, branch change, merge or deployment without owner approval.
10. Report source coverage, actual test evidence, remaining blockers and legal-review status. Start with parking vehicles; scooter compatibility only until parking acceptance.
