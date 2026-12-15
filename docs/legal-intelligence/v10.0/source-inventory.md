# Consolidated source inventory

The machine-readable registry is `consolidated-source-registry.json`; hashes and lengths must match retained originals. V9 and V9.2 manifests remain preserved. The registry is consolidated for handover, not a substitute for the official text. A null date/hash/span is an explicit gap. **Approved sources: 0; active sources: 0.**

## Priority primary and official records

| Source ID | Authority/source | Current use and relevant provision | Temporal/source status |
|---|---|---|---|
| `TA-BYLAW-VEHICLE-STANDING-1983-CONSOLIDATED` | Tel Aviv-Yafo municipality, convenience consolidation | §§1–4, 6, 6A–6B, 7, 10–12 appear in the retained copy; Gazette controls. | Original retained and hashed in V9.2. Complete Gazette chain, exact historical version and many effective dates unresolved. |
| `IL-CRIMINAL-PROCEDURE-LAW-1982-ORIGINAL` | Knesset official original publication | §§228–230 relevant to legacy fine-notice paths. | Historical original only; current consolidated amendments not secured. |
| `IL-ADMIN-TRAFFIC-VIOLATIONS-LAW-2024` | National legislation record / Gazette law | Transitional route matters to selected classes and fine ranges. | Current operational sources distinguish categories; complete commencement instruments and exact offense schedule not reconciled here. |
| `IL-TRAFFIC-ORDINANCE` | Knesset legislation database | Enabling powers and owner responsibility; provisions require current version review. | Current consolidated version and historical event-date text unresolved. |
| `IL-TRAFFIC-REGULATIONS-1961` | Ministry of Transport landing page for 11.10.2023 text | Regs. 22, 71–76, 72, 124 potentially relevant to signs and standing. | Readable text retrieved by prior research only at 2023 snapshot; amendments/current text not verified. |
| `IL-DISABLED-PARKING-ACT-1993-ORIGINAL` | Official Knesset original, retained PDF | Original §§2–3 conditions/exclusions. | Current consolidated amendments not retained. |
| `IL-AG-GUIDELINE-4-3040` | Attorney General, official PDF | §3 cancellation criteria incl. parking/breakdown examples; §2 process. | Document update history through 2011; current status/authority post-reform requires counsel. |
| `IL-MOJ-MOI-GUIDE-MUNICIPAL-FINE-ORDERS` | Official Ministry of Justice/Interior explanatory guide | Explains municipal fine-order schedules and national Traffic Fine Order item 3 for some vehicle-standing bylaw offenses. | Guide, not operative order; does not map an individual ticket/amount. |
| `IL-MOT-OFFENSE-SYMBOLS-2026-09-01` | Ministry of Transport official open-data table | Nationwide traffic offense symbols/descriptions/regulation columns; all 1,608 records retrieved for research. | Symbol table is not proven equivalent to Tel Aviv's internal parking notice codes and gives no validated city amount/effective interval mapping. |
| `TA-PARKING-PROCEDURE-LIVE` | Current City cancellation/challenge service page | Ordinary parking and separately listed administrative categories; procedure aid. | Dynamic page checked during V9.2; use with actual notice and capture dated version. |
| `IL-PARKING-JUDGMENT-HERZELIA-52855-01-23` | Government-hosted lower-court judgment | Sidewalk and possession/vehicle-use facts; mixed outcome. | Full text reviewed, one nonbinding case outside Tel Aviv; later treatment/counsel approval open. |
| `IL-PARKING-DECISION-SAFER-PLACE-12825-12-24` | Admin petition court-document copy, secondary host | LPR issues; procurement cancelled, merits posture limited, para. 7 reservation. | Full 4-page copy reviewed, primary docket/later treatment/counsel review outstanding. |
| Ombudsman complaint records | State Comptroller/Public Complaints Commission | Eilat app wrong-vehicle payment and Tiberias breakdown/tow examples. | Official summaries, not judicial precedent or success-rate evidence. |
| Tel Aviv City Auditor 2016 | Official municipal audit | Past record/signage failure examples. | Historical administrative audit; not proof of current defect or legal rule. |

## Exact span and integrity policy

`consolidated-source-registry.json` records all inherited V9 registry fields and V9.2 retained source files. Nine V9.2 originals have byte length and SHA-256 in `source-acquisition-manifest.json`; this validation re-hashes retained bytes. Where exact supporting text is not normalized, the registry explicitly says to inspect the original span. No legal text is quoted into the registry from memory. Dynamic/live HTML has no retained content hash and is not represented as immutable.

## Lifecycle meanings

- `research_lead`: candidate source or search pointer, not inspected sufficiently.
- `retrieved`: bytes/page acquired; does not mean text or applicability verified.
- `research_verified_pending_legal_review`: source content inspected for stated research use; no legal approval.
- `approved`: qualified Israeli counsel approved exact text, scope, proposition and effective dates. No V10 source has this status.
- `superseded`: retained historical version no longer current for the stated span; still available for historical-date review.

Never equate research verification with counsel approval or runtime activation.
