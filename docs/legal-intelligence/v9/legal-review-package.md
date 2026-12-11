# V9 counsel review package

**Requested reviewer:** qualified Israeli traffic-law attorney with municipal enforcement experience.  
**Purpose:** approve or reject source applicability and proposed drafting controls. This package is not itself a legal opinion.

## Materials for review

1. [Statutory and Tel Aviv source notes](statutory-source-notes.md) and [source manifest](source-registry-manifest.json).
2. [Case-law research notes](case-law-research-notes.md), including one full verified official decision and unverified leads.
3. [Proposed argument library](argument-library-proposed.md).
4. [Proposed prompt v0.2](legal-drafting-v0.2-proposed.md).
5. [100 synthetic evaluation fixtures](synthetic-evaluation.jsonl) and [review rubric](municipal-review-rubric.md).
6. [Gap analysis and release gates](gap-analysis.md).

## Questions requiring a written decision

### Sources and temporal law

- Which exact official gazette publication and amendments constitute the authoritative Tel Aviv vehicle-standing bylaw text for each relevant event period? What are publication and effective dates?
- What are the current consolidated texts and event-date versions of Criminal Procedure Law §§228–230, Traffic Ordinance, Traffic Regulations and Disabled Parking Law?
- Which enacted Administrative Traffic Violations Law schedules and signed postponement/commencement orders apply to each offense code, amount, vehicle type and date? Which ordinary car parking offences remain outside that route?
- What local fine/offense order and code table is issued for each Tel Aviv parking allegation? What source and date control?
- Is AG Guideline 4.3040 still applicable to the ordinary ticket route, and to what extent? Which State Attorney or prosecutor directives apply, and to which decision-maker and request category?
- Which provisions in current temporary parking permit amendments expired, were extended or replaced?
- Are the official municipality cancellation page and image-inspection instructions correctly described, including whether any request suspends collection or an appeal period?

### Case law

- Does the reviewed joined Herzelia verdict have any appeal, later treatment or publication correction?
- Which of its cited authorities are relevant and retrievable as full text? What are their exact holdings and precedential weight?
- What authorized access route is available for decisions not indexed openly? Confirm licensing/terms before any corpus acquisition.
- Which minimum case-law coverage is ethically and practically defensible when open official decisions are sparse?

### Drafting and activation

- Approve or amend the separation of notice allegations, user statements, document observations and verified facts.
- Define minimum metadata before a deadline or route may be returned.
- Approve the source authority hierarchy and whether selected official guidance can support procedural statements.
- Approve the distinction between factual reconsideration requests and legal defenses; define permitted wording without approved substantive sources.
- Review the unsafe/safe Hebrew examples and hard-failure list.
- Identify what qualifies as legal approval, who may approve, and how to document review and supersession.

## Approval record template

```text
Reviewer name and qualification:
Review date:
Source manifest version/hash:
Sources approved (IDs, exact provisions and date/category scope):
Sources rejected or returned for correction:
Approved interpretations and limitations:
Route/deadline rules approved and trigger dates:
Case authorities approved and weight:
Prompt changes required:
Evaluation hard failures or additions:
Signature/approval record reference:
```

No record is approved by silence or by inclusion in the manifest. Until a reviewer signs off on a source and its applicability fields, runtime status must remain inactive.
