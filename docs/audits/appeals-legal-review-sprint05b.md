# Appeals legal review packet

Prepared: 2026-12-09  
Jurisdiction in the current workflow: Tel Aviv-Yafo municipal parking only.  
Review status: **DRAFT FOR QUALIFIED COUNSEL; NO RECORD IS APPROVED FOR USE**.

## Current safeguards

- Every item in `services/appeals_service/services/legal_registry.py` remains `pending_legal_review`.
- Drafting currently emits no statutory citations from those pending items.
- No filing deadline is calculated from the violation or payment date.
- Ticket classification is separate from legal eligibility. Police, scooter, bicycle, public-transport-lane and unsupported notices must not inherit the municipal-parking route.
- Inspector conduct is represented as a separate request for review and is not automatically asserted as grounds to cancel a ticket.
- A user reviews and approves each draft; the system does not submit a municipal request.

## Counsel review requested

For each source record, please verify and document:

1. The primary authority, exact title/section, current text and official URL.
2. Whether it applies to municipal parking notices, public-transport-lane notices, or another category.
3. The relevant event/service date and effective date range, including amendments and transitional rules.
4. The correct application route and procedural deadlines for the ticket category.
5. Any distinctions among cancellation request, request to be tried, administrative review, and appeal after a decision.
6. Whether the proposed plain-language summary accurately distinguishes a possible argument from a legal entitlement or guaranteed outcome.
7. What evidence may properly support each suggested ground and what allegations must remain user-authored.

## Current registry records for review

The records below are research leads only. Their presence does not mean they are relevant, current, or activated:

- `il-criminal-procedure-229` — verify current applicability and procedural scope for a municipal fine notice.
- `il-traffic-ordinance` and `il-traffic-regulations` — verify which traffic-ticket categories they govern and whether they apply to the municipal parking workflow.
- `il-admin-traffic-violations-2024` — verify effective date, scope and relationship to older municipal notices.
- `tel-aviv-cancellation-procedure` and `tel-aviv-cancellation-forms` — verify the current Tel Aviv portal and distinct routes for cancellation, hearing, review of evidence and other requests.
- `tel-aviv-parking-bylaw-reference` — verify exact applicable bylaw sections and effective dates.
- `prosecutor-digital-applications` — verify authority, scope, current procedure and applicability to this notice type.

## Activation record required

No legal record should move from `pending_legal_review` until counsel supplies an approved source snapshot, exact applicable category, effective period, verified citation text and review date. Implement category, municipality and event-date filtering from those signed-off fields. Keep a review trail and source version/hash. No counsel approval was received for this packet.
