# Developer usage guide

1. Keep scope to ordinary Tel Aviv municipal car parking unless a separately approved scope is configured.
2. Review `TEAM-LEAD-README.md` and `KNOWN-LIMITATIONS.md` before using any source or prompt.
3. A source enters legal generation only after counsel records approval for exact bytes/hash, provision, proposition, category and effective period. Current V10 registry has no such records.
4. Unknown or city-local notice codes remain unsupported. Ask for the full notice and official source. Do not map a Ministry traffic symbol by descriptive similarity.
5. Treat `argument-library.json` as issue discovery. Select only case-supported items; the catalog contains procedural/evidence/discretion categories as well as candidate legal issues.
6. `reference-drafts.jsonl` examples are authored, synthetic, not filing-ready and not model outputs. Use for human discussion only.
7. `legal-drafting-v1.0.md` is not activated. Agent 2 must reconcile date, source retrieval and classification metadata in `INTEGRATION-CONTRACT.md` before integration.
8. Run `python3 docs/legal-intelligence/v10.0/scripts/validate_package.py` for static artifact integrity. It makes no network calls, model calls, API calls or application changes.
9. Keep `evaluation/heldout/heldout.jsonl` closed to prompt authors until prompt freeze and independent evaluation.
10. Do not submit forms or contact authorities from this package. Preserve exact draft hash and human review in the application workflow.
