# Final gap and coverage report

Snapshot: 2026-12-12. Repository evidence checked in V9.2, V9, skill references, current Appeals service models and validators.

## Verified baseline

- V9.2 contains the documented maps, nine retained PDFs, 42 unique issue taxonomy rows, two full judgment texts, two incomplete transcripts and two Ombudsman summaries. Its README explicitly says no V9.2 model evaluations and no counsel-approved source.
- V9's `synthetic-evaluation.jsonl` parses as 100 unique IDs: 80 `dev`, 20 `heldout`. This is a fixture inventory, not a completed model evaluation. Records have only `case_id`, `split`, `synthetic`, `category`, `scenario`, `input_summary`, `expected`, and `hard_failures`; there are no reference letters or bundled evidence. Categories: 96 ordinary parking, 2 administrative two-wheel, 1 bus lane, 1 unknown. Held-out entries are in the same file as development fixtures and reuse issue concepts; isolation is not enforced.
- V9 registry has 11 unique records; several have null hashes/byte lengths/effective dates and incomplete exact text fields. The nine V9.2 retained originals have measured bytes and hashes in its acquisition manifest. No source is counsel-approved or active.
- V9.2 says zero verified offense-code mappings. The official Ministry of Transport offense-symbol dataset is a nationwide symbol index (1,608 rows, updated 2026-09-01). It is not an authoritative crosswalk to Tel Aviv City's internal parking ticket codes, Tel Aviv bylaw sections, or fine amounts. Therefore exact Tel Aviv code coverage remains **0**. The dataset can aid later research only after ticket-specific mapping and fine-order checks.
- A Ministry of Justice/Interior guide describes the legal distinction between municipal fine orders and nationwide traffic fine orders. It says some vehicle-standing bylaw offenses are covered by national Traffic Fine Order item 3, while municipal schedules cover their own named provisions. This does not establish a given Tel Aviv ticket's schedule entry, amount, or effective date. See the source references in `source-inventory.md`.
- The current Appeals integration uses `StructuredDraftOutput`: `body`, `claims` (each `text`, `kind`, `supporting_fact_ids`, `supporting_source_ids`, `source_quotes`), `supporting_fact_ids`, `legal_source_ids`, `missing_information`, `conflicts`, `warnings`, and `requires_user_confirmation`. V9 proposed prompt's example shape is not compatible; V10 prompt below adopts the actual fields. The validator checks references and lexical support but cannot prove legal entailment or quote semantics.

## Code mapping result

Exact Tel Aviv notice-code to offense-to-provision-to-fine mappings verified: **0**. Do not guess. The national symbol table is adjacent evidence, not an accepted mapping. Current municipal schedules, the complete operative national fine order and historical rate/version materials were not obtained in a form sufficient to make event-date mappings. For each incoming notice with unknown code, omit legal provision, fine mapping, and code-derived argument; label `mapping_status=unsupported` and ask for a full readable notice or official schedule record.

## Research and engineering gaps

1. Current consolidated Traffic Regulations, the relevant local bylaw Gazette amendment chain, current §§228–230, current Disabled Parking Law and exact event-date source versions are not fully retained/verified.
2. Tel Aviv ordinary parking procedure must be distinguished from phased administrative traffic categories; exact notice title, issuer, code and receipt/service date are necessary. No individual deadline can be calculated from an event date alone.
3. AG Guideline 4.3040 is an official historic guidance document with updates through 2011; currentness and route applicability need counsel.
4. The 42-row catalog describes issue spots, not validated appeal grounds. Each remains research-only; the entries need deduplication/counsel review before any active library use.
5. Only two full decisions are in the V9.2 set; one is hosted by a secondary legal publisher, primary docket/later treatment outstanding. The two incomplete transcripts remain excluded.
6. Existing evaluation set has no full input/evidence bundles, rubric-rated reference outputs, or split isolation. V10 supplies authored examples and integrity checks but no live/model score.
7. No counsel approval, live model acceptance, production activation or runtime modifications are evidenced.

## Defects resolved in V10 artifacts

- Corrected package documentation to report 42 issue spots (not the old stale 30 count).
- Corrected Tiberias source URL to Annual Report 50 and disposition to the retained pages 196–197 summary.
- Defined the exact current Appeals output contract and called out the incompatibility with V9's proposed contract.
- Added a fail-closed integration contract, standalone artifact validator, separate held-out file, 20 authored reference examples, release manifest and counsel review worksheet.
