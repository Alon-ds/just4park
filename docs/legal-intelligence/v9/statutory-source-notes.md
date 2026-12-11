# V9.0 Statutory and Tel Aviv Parking Source Notes

**Research cut-off:** 2026-12-12 (Asia/Jerusalem)  
**Scope:** municipal parking notices for ordinary motor vehicles issued by Tel Aviv-Yafo. Administrative traffic violations are included only to mark category and transition boundaries.  
**Status:** research-verified source leads; **not approved legal rules**. No source in this note is eligible for runtime activation. An Israeli traffic-law attorney must verify the law in force on the event/notice dates, the current official gazette text, and exact route before legal use.

## Key result for Agent 2

The notice must be classified from its face, legal basis/offense code, issuing authority, issue/event date, amount, and notice form before the agent selects a route. Current Tel Aviv instructions show distinct “notice of payment of fine” and “notice of decision to impose a fine” flows. The newer administrative-traffic process has phased/category-specific commencement. The city page currently identifies ordinary parking notices as retaining the court-request flow while certain public-transport-lane and two-wheel/e-bike/scooter notices use an administrative objection/appeal flow. Do not infer that the administrative route applies to ordinary car-parking tickets merely because the notice concerns a vehicle or parking.

For the ordinary Tel Aviv parking route, the municipality currently states a 30-day period from receipt for a cancellation request and a 90-day period from receipt to request trial, or 30 days after the prosecutor's rejection when the cancellation request was timely. These are descriptions of the municipality's current route. A case-specific deadline still requires the actual notice, its delivery date, governing statutory text and any extension, holiday, service, or transitional rule.

## Source lifecycle and evidence levels

Lifecycle labels follow the project policy: `discovered -> retrieved -> verified -> approved -> active`. Here, `verified` means the issuing authority and the referenced document/page were directly inspected on the stated date; it does not mean that legal applicability was opined on. `approved` requires qualified legal review and is absent throughout this note. Exact quotations below are limited to short excerpts; use the linked official source for full text.

| Stable source ID | Issuer / source | Type and directly checked material | Evidence status | Restrictions before legal use |
|---|---|---|---|---|
| `TA-BYLAW-VEHICLE-STANDING-1983-CONSOLIDATED` | Tel Aviv-Yafo municipal legal service | Consolidated bylaw PDF, titled 1983; §§1-4, 6-7, 10-12, 16 and schedules inspected. [Official PDF](https://www.tel-aviv.gov.il/Bylaws/%D7%97%D7%95%D7%A7%20%D7%A2%D7%96%D7%A8%20%D7%9C%D7%AA%D7%9C-%D7%90%D7%91%D7%99%D7%91-%D7%99%D7%A4%D7%95%20%28%D7%94%D7%A2%D7%9E%D7%93%D7%AA%20%D7%A8%D7%9B%D7%91%20%D7%95%D7%97%D7%A0%D7%99%D7%99%D7%AA%D7%95%29.pdf) | Retrieved and text-checked 2026-12-12 | Consolidation date and completeness of amendment incorporation are not stated in the PDF extraction. Verify official gazette amendments and exact historical version for each event date. |
| `TA-BYLAWS-INDEX` | Tel Aviv-Yafo Municipality | Bylaw index identifies the 1983 vehicle-standing bylaw and warns the gazette text controls in case of conflict. [Official index](https://www.tel-aviv.gov.il/About/pages/bylaws.aspx) | Retrieved 2026-12-12 | Index is dynamically rendered and does not expose a complete amendment timeline in the text extraction. |
| `TA-BYLAW-AMEND-2020` | Tel Aviv-Yafo City Council, meeting 34 | Official city protocol contains the 2020 amendment, deleting §4(ז). [Official city PDF](https://www.tel-aviv.gov.il/About/DocLib6/%D7%A4%D7%A8%D7%95%D7%98%D7%95%D7%A7%D7%95%D7%9C%20%D7%99%D7%A9%D7%99%D7%91%D7%AA%20%D7%9E%D7%95%D7%A2%D7%A6%D7%AA%20%D7%94%D7%A2%D7%99%D7%A8%20%D7%9E%D7%A1%D7%A4%D7%A8%2034.pdf) | Retrieved 2026-12-12 | Protocol confirms council approval, not by itself final publication/effective date. Locate the signed gazette notice and check subsequent amendment. |
| `TA-BYLAW-AMEND-2024-PARKING-PERMITS` | Tel Aviv-Yafo Finance Committee / City Council | Committee protocol 5/24 includes proposed amendment to §4 on resident permits, dwelling-unit quota, fees, and validity; city council meeting 6 (2024-06-03) is identified as approving it. [Official accessible committee protocol](https://www.tel-aviv.gov.il/Transparency/DocLib3/%D7%A4%D7%A8%D7%95%D7%98%D7%95%D7%A7%D7%95%D7%9C%20%D7%95%D7%A2%D7%93%D7%AA%20%D7%9B%D7%A1%D7%A4%D7%99%D7%9D%205-24%20-%20%D7%9E%D7%95%D7%A0%D7%92%D7%A9.pdf) | Retrieved and proposal inspected 2026-12-12 | This is council material, not a substitute for the final publication, signatures, approvals, and effective-date clauses. The later temporary amendment indicates the implementation changed. |
| `TA-BYLAW-AMEND-2024-TEMPORARY` | Tel Aviv-Yafo City Council meeting 16 (2024-12-23) | Official protocol states a temporary amendment through the transition period under Traffic Ordinance §77(a3), effective 2025-01-01; it allowed up to 120 cumulative daily minutes outside permit zone subject to payment-session condition, removed certain second-permit fees, and repealed a 2022 temporary bylaw. [Official city PDF, pp. 49-51](https://www.tel-aviv.gov.il/About/DocLib6/%D7%A4%D7%A8%D7%95%D7%98%D7%95%D7%A7%D7%95%D7%9C%20%D7%99%D7%A9%D7%99%D7%91%D7%AA%20%D7%9E%D7%95%D7%A2%D7%A6%D7%AA%20%D7%94%D7%A2%D7%99%D7%A8%20%D7%9E%D7%A1%D7%A4%D7%A8%2016.pdf) | Retrieved 2026-12-12 | The council protocol reproduces the measure and approval. Verify promulgation/ministerial consent and then-current status; do not assume all effects remained in force after the cited transition date. |
| `TA-PARKING-PROCEDURE-LIVE` | Tel Aviv-Yafo Municipality | Current cancellation/objection, review-of-image, and trial-request webpage. [Official page](https://www.tel-aviv.gov.il/About/Pages/CancelReports.aspx) | Retrieved 2026-12-12 | Live administrative instructions, not legislation; preserve a dated snapshot and recheck before showing deadlines. |
| `IL-CRIMINAL-PROCEDURE-1982-ORIGINAL` | Knesset / official gazette | Original Criminal Procedure Law (Consolidated Version), 1982 publication. [Official Knesset PDF](https://fs.knesset.gov.il/10/law/10_lsr_311020.PDF) | Retrieved 2026-12-12 | Original publication only, not a current consolidated text. Do not quote it as current law without checking every amendment. |
| `IL-CRIMINAL-PROCEDURE-AMENDMENT-98` | Knesset legislation record | Knesset record identifies indirect amendment no. 98 by the Administrative Traffic Violations Law, published 2024-08-07, at Official Gazette 3278, p. 1346. [Knesset record](https://main.knesset.gov.il/apps-lgs/legislation/main/laws/2001122) | Retrieved metadata 2026-12-12 | The amendment text and all later amendments need review. The administrative regime may displace the old §§229-230 path for covered violations; do not generalize. |
| `IL-CRIMINAL-PROCEDURE-AMENDMENT-101` | Knesset legislation record | Knesset record also shows direct amendment no. 101 (2025-11-04), confirming post-2024 changes exist. [Knesset record](https://main.knesset.gov.il/apps-lgs/legislation/main/laws/2001122) | Retrieved metadata 2026-12-12 | Scope/effect on §§229-230 not resolved here. |
| `IL-TRAFFIC-ORDINANCE` | Knesset National Legislation Database | Official law record with amendment history, including amendments 134 and 137-139 (2024-2026). [Knesset record](https://main.knesset.gov.il/Activity/Legislation/Laws/Pages/LawPrimary.aspx?lawitemid=2000933&st=lawlawsvalidity&t=lawlaws) | Retrieved metadata 2026-12-12 | The record is dynamic and current consolidated text was not retrieved. Review amendments that affect parking fees, local enforcement, liability, and transitions. |
| `IL-TRAFFIC-REGULATIONS-1961` | Ministry of Transport / official government page | Government page for the 1961 Traffic Regulations. [Official landing page](https://www.gov.il/he/pages/traffic_regulations-10-2023) | Discovered and page checked 2026-12-12 | The page did not expose readable regulation text during this pass. Obtain the official consolidated text and event-date amendment history before quoting a regulation or marking/sign rules. |
| `IL-ADMIN-TRAFFIC-VIOLATIONS-2024` | Knesset National Legislation Database | Official record identifies publication 2024-08-07 (Official Gazette 3278, p. 1328) and a recorded commencement date initially displayed as 2025-11-07. [Knesset law record](https://main.knesset.gov.il/activity/legislation/laws/pages/LawPrimary.aspx?lawitemid=2221731&st=lawlaws) | Retrieved metadata and legislative summary 2026-12-12 | The Knesset record's nominal commencement field conflicts with later public authority implementation pages identifying 2026-02-08. Resolve against signed postponement/commencement instruments and the law's phased schedules. |
| `IL-ADMIN-TRAFFIC-IMPLEMENTATION-TLV` | Tel Aviv-Yafo Municipality | City page identifies administrative notices and category/amount/date exceptions, including two-wheel/e-bike/scooter and public transport lane. It states some notices dated from 2026-02-08 (up to ₪500) and from 2026-08-09 (₪750+) follow the administrative objection/appeal route, with stated statutory exceptions. [Official city page](https://www.tel-aviv.gov.il/About/Pages/CancelReports.aspx) | Retrieved 2026-12-12 | This is an operational summary. Match exact offense, amount, exclusion, notice title, delivery date and applicable official commencement order. It does not say ordinary vehicle-parking notices use this route. |
| `IL-DISABLED-PARKING-ACT-1993` | Knesset / official gazette | Official law record gives original publication 1993-12-02 and last direct amendment recorded 2017-12-28. [Knesset law record](https://main.knesset.gov.il/Activity/Legislation/Laws/Pages/LawPrimary.aspx?lawitemid=2000666&st=lawlawsvalidity) and [original publication PDF](https://fs.knesset.gov.il/13/law/13_lsr_210969.PDF) | Retrieved metadata and original text 2026-12-12 | Original publication is not a current consolidation. Verify amendments, current eligibility, vehicle/tag registration, exceptions, and photography requirements. Do not imply that a disabled tag universally authorizes prohibited parking. |
| `IL-MUNICIPALITIES-ORDINANCE` | Knesset / official gazette | Municipal bylaw source authority is identified in City bylaw preamble as §§250-251; Ministry of Interior guidance describes §250 authority. [Official Ministry guidance](https://www.gov.il/BlobFolder/guide/financial-bylaw-1/he/home_main_local-government_bylaw_file_financial-bylaw-051.pdf) | Retrieved 2026-12-12 | Guidance is secondary explanatory material; obtain current consolidated ordinance and amendments for statutory quotation and competence review. |
| `IL-AG-GUIDELINE-4-3040` | Attorney General / Ministry of Justice | Official PDF, 9 pages, title guideline 4.3040; cover lists history through 2011. [Official PDF](https://www.gov.il/BlobFolder/generalpage/adm-dep-stock-3/he/4.3040.pdf) | Retrieved; metadata/cover inspected 2026-12-12 | Not a primary statute and predates the 2024 law. Verify current applicability and any superseding guidance. Its late-request/cancellation considerations must not automatically be imported into the new administrative-notice route. |

## Direct statutory observations

### Tel Aviv vehicle-standing bylaw

The current municipality PDF is titled “Tel Aviv-Yafo By-Law (Standing and Parking of Vehicles), 1983.” Its preamble cites Municipalities Ordinance §§250-251 and Traffic Ordinance §§270 and 77. The text inspected includes:

- §2: city council authority to prohibit, limit, and regulate vehicle standing/parking by area, vehicle type, time, and capacity, subject to the stated consultation requirement.
- §3: establishing a regulated-parking location; the text connects a signed regulated place with the parking-control fee and locally displayed conditions.
- §4: resident permit conditions, area marking, application and registration requirements; the consolidated PDF includes subsections marked repealed and updated fees, so subsection lettering/version must be checked against the event date.
- §6(a)-(b): prohibits parking where the council prohibition is marked by a sign or a sign lawfully placed; sets compliance conditions for a regulated space.
- §6(c): identifies obstruction/traffic interference and obscuring signs as prohibitions.
- §6(d)(2a): prohibits parking on a sidewalk except at a place regulated for vehicle standing/parking under the bylaw.
- §6(z) (as extracted): narrow conditions for parking by a vehicle with a disabled tag in an otherwise prohibited place, with further listed exceptions. This provision must be read together with the Disabled Parking Act and signage/location facts.
- §6A: permits the council, with the stated consultation, to designate part of a sidewalk for a specified vehicle type if reasonable pedestrian passage remains and the place is signed.
- §7: a broken-down vehicle must be placed as close as possible to the right edge, only for necessary repair or until moved, and repaired/moved without delay.
- §10: signposting is used for places, restrictions, and arrangements made under §2.
- §12(a): in a regulated space, subject to §4, fee payment is required; failure to follow payment-instrument instructions is prima facie evidence of nonpayment, unless proved otherwise.
- §16: repeals the 1954 predecessor.

These are relevant provisions for issue spotting, not a conclusion that a cited violation is valid or that an asserted exception applies. Obtain actual notice offense wording, local signage/marking evidence, event-date text, and approved plans/orders where relevant.

### Amendment map found; not a complete legislative history

The city bylaw index marks replacement relationships but its rendered text does not provide a complete amendment table. This research located official City material showing at least:

1. Base bylaw, 1983 (official consolidated PDF).
2. A 2020 amendment to §4, shown in the City Council meeting 34 protocol; it deletes subsection §4(ז).
3. A proposed/approved 2024 bylaw amendment dealing with resident permit allocation, second permits, fees and validity, in Finance Committee protocol 5/24 and City Council meeting 6.
4. A further temporary 2024 amendment approved at City Council meeting 16 on 2024-12-23, effective 2025-01-01 according to the protocol; it temporarily introduced the 120-minute outside-zone arrangement during a transition, made listed fee changes, and repealed the 2022 temporary bylaw.

This list is a verified *minimum*, not all amendments. Search the official gazette and obtain signed instruments, ministerial approvals, publication dates, amendments and current consolidation before representing the amendment history as complete. The current PDF's effective interval and which 2024 measures survived later national amendments remain unresolved.

### Notice route and procedure

The current municipal page (retrieved 2026-12-12) separates:

- Ordinary “notice of payment of fine” for parking: the City states a written cancellation request within 30 days of receipt and a trial request within 90 days of receipt, or 30 days from receipt of a timely cancellation decision; a timely request suspends collection/late additions according to the page.
- “Notice of decision to impose a fine” under the newer traffic administrative process: the City identifies category-specific objection and tribunal appeal instructions, dates, fine thresholds, and exclusions for some two-wheel/e-bike/scooter notices. It separately identifies public-transport-lane tickets from 2026-02-08.
- A request to inspect a video/image is a separate procedure and does not stop statutory deadlines, as the City page expressly cautions.

Section 229 of the Criminal Procedure Law is the traditional fine-notice route, but the 2024 Administrative Traffic Violations Law amends several adjacent statutes, including Criminal Procedure Law amendment no. 98. Never use the 229/230 route solely by offense label or a remembered 30/90-day rule. First confirm whether the notice is an ordinary fine notice, a covered administrative notice, or another local-law route. The original 1982 gazette is not a current consolidated version; the current full text of §§229-230 and the 2024 amendment's interaction with each covered category were not resolved here.

### Administrative Traffic Violations Law and transition risk

The Knesset database states the 2024 Act was published on 2024-08-07 and initially lists a 2025-11-07 start date. Current Tel Aviv City instructions instead operationalize selected categories beginning 2026-02-08 and 2026-08-09. These dates reflect different components of the phased/extended scheme; they should not be collapsed into a single system-wide effective date. Knesset legislative history for the 2024 enactment describes a phased rollout and authority to defer. Obtain the enacted full Act, every signed postponement/commencement order, the additions/amendments to the schedules, and the exact offense-code mapping for the ticket.

The same Knesset record shows indirect amendments to the Traffic Ordinance, Police Ordinance, Criminal Procedure Law, Courts Law, Administrative Courts Law, the municipal traffic enforcement law, and fines-collection legislation. Traffic Ordinance amendment numbers 137-139 (2025-2026) are separately recorded. The city bylaw's own temporary amendment refers to Traffic Ordinance §77(a3). This is a strong versioning warning: neither the 2024 Act's enactment date nor its nominal initial commencement date alone determines the path for an individual municipal ticket.

## Required missing retrievals before approval

1. Current official gazette/consolidated text for Criminal Procedure Law §§228-230, including amendment 98 and all later applicable amendments.
2. Full enacted Administrative Traffic Violations Act and each commencement/postponement instrument; exact schedules mapping offense code, amount, offender and issuing authority to each phase.
3. Current Traffic Ordinance and Traffic Regulations text plus event-date amendment history for every cited parking/sign/marking provision.
4. Official Gazette publication copies for each Tel Aviv bylaw amendment identified above; exhaustive amendment list and historical texts for each event-date window.
5. Municipalities Ordinance current §§250-252, 265 and all relevant legal approvals/publication steps for local subordinate legislation.
6. Current consolidated Disabled Parking Act; verify interaction with the City bylaw and the actual notice grounds.
7. Exact fine-offense order and offense-code schedule for the citation, including amendments and current amount. Do not map a municipality's code based on a similar offence description.
8. Current, applicable Attorney General / State Attorney guidelines for ordinary fines versus administrative traffic notices, including the status of 4.3040 and any 2024-era replacement.

## Manifest fields and acceptance contract

Every extracted legal chunk should carry:

```json
{
  "source_id": "stable-id",
  "title_official": "official Hebrew title",
  "source_type": "statute|bylaw|amendment|guidance|procedure|judgment",
  "canonical_url": "https://...",
  "provision": "section/subsection/schedule",
  "jurisdiction": ["Israel", "Tel Aviv-Yafo"],
  "publication_date": "YYYY-MM-DD|null",
  "effective_from": "YYYY-MM-DD|null",
  "effective_to": "YYYY-MM-DD|null",
  "retrieved_at": "YYYY-MM-DDThh:mm:ss+02:00",
  "mime_type": "application/pdf|text/html",
  "byte_length": null,
  "sha256": null,
  "applicable_notice_types": [],
  "offense_codes": [],
  "source_authority": "gazette|legislature|municipality|executive_guidance|other",
  "review_status": "discovered|retrieved|verified|pending_legal_review|approved|superseded",
  "reviewer": null,
  "reviewed_at": null,
  "limitations": [],
  "supersedes": [],
  "superseded_by": []
}
```

`byte_length`/`sha256` are deliberately null here because this pass did not download bytes for all listed artifacts into the repository or a complete acquisition pipeline. Do not copy hashes from other versions or from a previous dossier without verifying the exact bytes and retrieval URL.

## Runtime prohibitions implied by this research

- No automatic source activation; all sources remain pending qualified legal review.
- No hardcoded general deadlines from the event date; require notice type, delivery and route.
- No “disabled parking permits parking anywhere” claim; check statutory and bylaw conditions and exceptions.
- No automatic payment-app defense; separate payment record, correct zone, vehicle registration, active time, signage and local rules.
- No assumption that resident permit, app, temporary amendment, or fee schedule is unchanged; bind retrieval by event date and location.
- If approved excerpt is absent, draft factual reconsideration only, with procedure uncertainty stated separately.

## Research limitations

This is not a comprehensive statute consolidation or an attorney's interpretation. The official municipality procedure is live and may change; some official legislative database pages are dynamically rendered and expose metadata without the underlying text. The directly inspected city council protocols confirm proposals and council decisions, not every required publication/consent step. The municipality's consolidated bylaw copy does not state its consolidation date. No final offense-code mapping, signed commencement-order chain, exhaustive amendment inventory, or complete current §§229-230 text was established. The note contains no legal approvals and no court holdings.
