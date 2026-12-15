# V9.2 research and evaluation coverage audit

**Snapshot:** 2026-12-12. This is an inventory and release-gap audit, not a model evaluation or legal sign-off.

## Counts actually established

| Item | Actual status | Meaning |
|---|---:|---|
| Acquired original PDFs | 9 | 8 distinct source documents plus one additional Ombudsman report; all listed with byte count/hash in `source-acquisition-manifest.json`. |
| Full judicial decision texts reviewed | 2 | One government-hosted Magistrates' Court judgment; one complete four-page court-document copy from a secondary legal publisher. Neither is counsel-approved. |
| Incomplete judicial transcripts | 2 | Paywall/truncation prevents full holding verification; excluded from full-text count and drafting citations. |
| Official Ombudsman experiences | 2 | Complaint summaries only; not judicial precedent and no outcome-rate inference. |
| Issue-spotting entries | 30 | Taxonomy only; not 30 validated defenses. See `argument-library.json`. |
| Verified parking offense-code mappings | 0 | No exact current code/provision/amount mapping acquired. |
| V9.2 model evaluations run | 0 | No outputs were generated or scored in this research task. |
| Lawyer-approved active legal sources | 0 | All V9.2 source materials remain research-only pending legal review. |
| 50-case judicial corpus target | Not met | The corpus is incomplete and no completeness claim is made. |

## Earlier V9 evaluation-set audit

The existing V9 evaluation material was inspected as a dataset artifact, not rerun. It contains 100 JSONL case records: 80 development and 20 held out. Cases are mostly summaries with expected tokens rather than full source documents and reference appeal drafts. Dev and held-out partitions share issue concepts, so the split does not establish robust generalization. There is no completed rubric scoring, qualified lawyer review, blinded adjudication, or statistical result. Counts establish record volume only, not quality, legal accuracy, or release readiness.

## Blocking gaps before any legal-facing launch

1. Retrieve event-date primary texts and Gazette amendment lineage for the Tel Aviv bylaw and relevant national statutes/regulations.
2. Obtain current consolidated Criminal Procedure Law §§228–230, Traffic Ordinance/Regulations, Disabled Parking Law, commencement orders for the Administrative Traffic Violations Law, and exact municipal/national fine schedules.
3. Obtain primary docket copy and later-treatment research for *Safer Place*; acquire full primary texts for the two incomplete appellate leads and broaden case coverage across ordinary car-parking issue types.
4. Have qualified Israeli counsel review every relied-on excerpt and proposition, including the current status of AG Guideline 4.3040 and the effect of the 2024 administrative reform.
5. Create a de-identified, source-backed evaluation set with complete ticket and evidence bundles, counsel-approved reference drafts, hard-negative cases and a genuinely separated held-out set. Score all rubric dimensions and log disagreements.
6. Implement and verify route/deadline classification, event-date source selection, citation entailment, contradiction handling, Hebrew quality and safe abstention; current code checks cannot substitute for these legal evaluations.

## Acceptance gates proposed for the next research iteration

- Every active legal proposition has a primary-source excerpt, verified effective interval, hash and counsel reviewer.
- Every cited case has a full primary or authenticated text, exact proposition, procedural posture, weight and later-treatment check.
- Zero unsupported facts, invented citations, wrong-route outputs, deadline calculations from event date alone, or sensitive-data leakage in hard-fail evaluation cases.
- Qualified Israeli counsel completes independent review; target rubric score remains the project's stated >=90/100, not a prediction of case success.
- Report mock, live model and municipal-route validation separately. No live submission or paid infrastructure is part of this V9.2 research pass.
