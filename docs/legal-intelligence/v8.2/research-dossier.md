# just4park Legal Intelligence V8.2 — Research Dossier

**Snapshot date:** 2026-12-11  
**Status:** Research baseline only. Every legal source and interpretation below is **pending review and approval by a qualified Israeli lawyer**. The runtime registry must remain fail-closed until that approval is recorded.

## Scope and decision boundary

This dossier supports issue triage and source collection for municipal parking notices. It is not legal advice and does not establish whether an individual notice is valid. The notice category, issuing authority, offense code, date, amount, location, and applicable transition rules must be confirmed from the actual notice before selecting a route or deadline. A scooter/e-bike or other administrative notice must not be treated as an ordinary parking ticket based only on the fact that a vehicle was parked.

No private appeal, personal identifier, ticket image, or user evidence belongs in this research corpus. Store public legal materials and synthetic evaluations separately from appeal records.

## Primary-source register

| ID | Source and version | Relevant use | Status / limitation |
|---|---|---|---|
| `TA_BYLAW_PARKING` | Tel Aviv-Yafo Municipal By-Law (Parking and Vehicle Standing), official municipality PDF: https://www.tel-aviv.gov.il/Bylaws/חוק%20עזר%20לתל-אביב-יפו%20(העמדת%20רכב%20וחנייתו).pdf | Local parking restrictions, signs, sidewalk and vehicle-breakdown provisions. The retrieved copy includes §6 and §7. | Pending counsel review. Confirm consolidated text and amendment history before quoting a subsection. |
| `TA_CURRENT_PROCEDURE` | Tel Aviv-Yafo Municipality, “Cancel a parking report”: https://www.tel-aviv.gov.il/About/Pages/CancelReports.aspx | Current municipality instructions distinguish ordinary parking-ticket requests from other notice categories and describe filing routes and time windows. | Live page snapshot 2026-12-11; save an archived copy and recheck before production use. Do not transfer ordinary-ticket deadlines to administrative notices. |
| `AG_4_3040` | Attorney General Guideline 4.3040, “Handling requests to cancel a fine” (official PDF): https://www.gov.il/BlobFolder/generalpage/adm-dep-stock-3/he/4.3040.pdf | Historical framework for cancellation requests and reasons for late filing. | PDF states 2011 update. Pre-dates later administrative traffic-violation reforms; counsel must confirm present applicability and superseding instruments. |
| `AG_FINE_CANCELLATION` | State Attorney guidance, “Cancellation of a fine by a prosecutor” (official PDF): https://www.gov.il/BlobFolder/generalpage/adm-dep-stock-3/he/cancel_fine_officials.pdf | Prosecutorial cancellation considerations. | Retrieved official document; its scope and current validity require counsel review. Not an automatic municipal decision rule. |
| `ADMIN_TRAFFIC_LAW` | Administrative Traffic Violations Law, 2024, official Knesset publication record: https://main.knesset.gov.il/activity/legislation/laws/pages/LawPrimary.aspx?lawitemid=2221731&st=lawlaws | Identifies the newer administrative enforcement framework. | Verify current consolidated text, amendments, commencement orders, and category-specific transition dates. Do not infer coverage from the law title. |
| `TRAFFIC_SIGNS` | Ministry of Transport, official traffic signs board: https://www.gov.il/he/pages/tamrurim_7924_01_18 | Sign identification and official sign diagrams. | Confirm the sign version in force on the event date and the sign actually installed at the location. |
| `SEGAL_52855_01_23` | Small-claims/traffic proceeding, Segal v. State of Israel, 52855-01-23, official decision PDF: https://www.gov.il/BlobFolder/dynamiccollectorresultitem/decision52855-01-23/he/52855-01-23.pdf | Illustrates that proof about possession/use of a vehicle can matter to responsibility. | Fact-specific, non-binding decision; it also found a sidewalk-parking violation. Not a general defense or precedent for Tel Aviv notices. |

## Verified research observations (not approved legal rules)

1. The municipality’s current page separates ordinary parking-report procedures from newer administrative-violation routes. The notice classification is therefore a blocking fact, not a drafting detail.
2. The municipality page describes a 30-day request period for the ordinary parking-report route and a trial-request period stated there as 90 days from the notice or 30 days after rejection. These periods must be verified against the notice, governing law, and current page at the time of use. Do not show a calculated deadline until the route is confirmed.
3. The retrieved municipal by-law copy contains provisions addressing signed parking restrictions, designated sidewalk parking, and vehicles that break down. Exact subsection wording, current consolidation, and application to the charged facts require review.
4. Guideline 4.3040 describes a 30-day ordinary request period and limited late-request treatment, but the retrieved copy is dated 2011. Do not apply it automatically to post-reform administrative notices.
5. Segal is mixed and narrow: the court found sidewalk parking contrary to the cited regulation, while accepting evidence that the defendant was not in possession/use of the vehicle for the relevant responsibility question. Do not extract a universal outcome from it.

## Runtime policy

- Keep legal source records `pending_review` and excluded from `active_records()` until a lawyer records source approval, exact applicable provision, effective dates, jurisdiction/category, and review date.
- Never fabricate a statute, deadline, court citation, quote, or success probability. If category or effective date is unclear, ask for the notice or say the route cannot be determined.
- The Sonnet prompt must receive only approved sources. At this snapshot there are no counsel-approved sources, so no legal proposition should be presented as verified law.
- Drafts remain user-reviewed, do not submit automatically, and must preserve the distinction between confirmed facts, user allegations, missing evidence, and legal analysis.

## Acquisition and integrity record

The prior research pass downloaded official documents to temporary storage and computed SHA-256 digests. The files were not installed into an active legal registry because counsel approval is outstanding. Current legal-corpus manifests should record the final downloaded bytes, source URL, retrieval timestamp, MIME type, file size, SHA-256, jurisdiction, effective interval, reviewer, and approval status. Re-download the live municipality procedure page before any production activation.
