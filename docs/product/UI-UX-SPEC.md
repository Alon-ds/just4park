# just4park - Product UI/UX Specification

Status: owner-approved direction from the December 2 conversation, with proposed detailed implementation defaults for review. This is a product reference, not a claim that the UI exists. The approved conversation covered the search form, route calculation and fallback, TOP 3 public lots, separate private inventory, host request management, calendar and routine suggestions, and appeals. Exact layout, colors, labels, spacing, breakpoints and additional accessibility behaviors below are design proposals. Do not silently change business rules. Supersede conflicting older UI details only after owner approval.

## Read first

- [Design tokens](ui-ux/tokens.json)
- [Interactive offline reference prototype](ui-ux/prototype.html) (download the raw HTML, open locally; GitHub source view is not a hosted app).
- [Desktop search and recommendations](ui-ux/search-desktop.svg)
- [Mobile search and location fallback](ui-ux/search-mobile.svg)
- [Host requests and availability calendar](ui-ux/host-requests.svg)
- [Routines and appeals](ui-ux/routines-appeals.svg)
- [Engineering control center #59](https://github.com/Alon-ds/just4park/issues/59), canonical NEXT-001 through NEXT-060.
- Existing product reference: [docs/spec.md](../spec.md). Older references describe different marketplace modes and provider choices; current approved scope takes precedence only where explicit.

All visual examples are fictional, static or fixture-based UI references, not evidence of live results or actual implemented features. The prototype makes no external network calls and does not store personal data. Keep production code, tests and docs English-only; place Hebrew UI strings in existing localization module using escaped Unicode (these reference files use numeric character references).

## 1. Product principles

1. A driver should be able to search without fighting location permissions or entering unnecessary data. Auto-fill where supported; allow every relevant manual correction.
2. One clear primary action per section. Every visible control must have a real implementation, explicit disabled reason or be withheld behind a feature flag. Never display a nonfunctional placeholder as production.
3. Use reliable data. Missing information stays unknown; show status, reason, source/freshness where useful. Never fabricate price, availability, coordinate, ETA, images, address, legal claim or booking confirmation.
4. Separate public parking information/navigation from private/commercial inventory requests and booking. Public lots do not support guaranteed reservations.
5. Preserve user control. No automatic external submission, background tracking, silent IP fallback, unapproved paid APIs or auto-booking.
6. Current implementation scope: no weather features and no new CV/camera functionality. Leave existing camera route, privacy and tests untouched. No unvalidated forecast probability in production.
7. Marketplace eligibility: preserve existing owner/host and rental-right restrictions. Earlier product direction excluded individual private owners in favor of municipal/company-operated lots, while later UI discussion describes owner/host requests. The host UI below is for eligible inventory and does NOT authorize expanding eligibility, residential/shared parking, or a new payment/booking policy. Resolve scope with the owner before changing eligibility or activation. Existing instant-confirmation paths may remain for explicitly eligible inventory; request-based approval is a proposed separate workflow, not a relabelled instant booking.

## 2. Design language and component library (UX-01)

Use [tokens.json](ui-ux/tokens.json). Suggested style: clean utility-first, warm white cards, subtle borders, teal primary, restrained semantic status colors. Current stylesheet frontend/src/index.css is blue; migrate shared tokens incrementally, not a global destructive rewrite. Keep existing React/Vite/TypeScript and use reusable CSS classes or existing component patterns rather than introducing another design framework by default.

| Element | Specification |
| --- | --- |
| Typography | 28 px page heading desktop, 24 mobile; 20 section; 18 card; 16 body; 14 label; 13 minimum metadata. Numeric metrics use tabular figures. Use system Hebrew-capable font. |
| Layout | RTL document and logical CSS properties. Use dir=ltr only for email, coordinates, numbers/timestamps when needed. Desktop max 1280px; right-hand search panel 360-400px and left map/results; mobile one column with form then map/results, no horizontal scroll. |
| Spacing | 4px base; 8/12 inside controls, 16/24 cards, 24/32 sections. 44px minimum touch targets. |
| Primary | Filled teal; verb-led, clear action; full width on mobile. Disabled while pending and show progress label. |
| Secondary | Outlined or quiet text button; used for retry, edit, details, saved locations. |
| Destructive | Red outlined button, separate from primary; confirm cancellation or irreversible removal; not simply a red icon. |
| Forms | Visible labels, help and inline error; accessible required/invalid state; no placeholder-only labels. |
| Status | Text + icon/dot; green available/confirmed, amber limited/pending/stale, red full/rejected, grey unknown/closed, blue private. Never rely on color alone. |
| Cards | Same anatomy: title, status, key metrics, details, actions. Use neutral unknown labels rather than blank or zero. |
| Maps | Existing Map/Leaflet first. Distinct origin/destination pins, lot markers keyed by stable IDs, list/map selection synchronized. Map optional; equivalent non-map selection. |
| Accessibility | WCAG 2.2 AA target; contrast 4.5:1 normal text, visible keyboard focus, logical tab order, dialogs restore focus, status announcements, reduced motion, no overflow at 320px. Verify with tests/manual review. |

Reusable components: AppShell, PageHeading, PrimaryButton, SecondaryButton, StatusPill, FieldError, AsyncState, EmptyState, ConfirmationDialog, AddressInput, OriginSelector, ArrivalTimeField, PriceSummary, RecommendedLotCard, PrivateListingCard, Map, RequestCard, AvailabilityCalendar, RoutineSuggestion, DocumentUpload, AppealReview. Reuse existing names/components where present; these are target responsibilities, not a requirement to create duplicates.

## 3. Navigation and shell (UX-02)

Existing App.tsx routes and Layout.tsx are the starting point. Preserve auth and role checks.

| Hebrew label | Route / target | Behavior |
| --- | --- | --- |
| &#1495;&#1497;&#1508;&#1493;&#1513; &#1495;&#1504;&#1497;&#1492; | / | Default landing page. |
| &#1492;&#1492;&#1494;&#1502;&#1504;&#1493;&#1514; &#1513;&#1500;&#1497; | /bookings | Driver bookings and requests, with states. |
| &#1492;&#1495;&#1504;&#1497;&#1493;&#1514; &#1513;&#1500;&#1497; | /host | Eligible hosts: listings and calendar. Existing become-host flow retained. |
| &#1489;&#1511;&#1513;&#1493;&#1514; &#1495;&#1504;&#1497;&#1492; | /host/requests or host sub-tab | Proposed route/sub-tab; only render when backed by authorized request API. |
| &#1506;&#1493;&#1494;&#1512; &#1495;&#1499;&#1501; | /chat | Grounded assistant; confirmation required for booking actions. |
| &#1506;&#1512;&#1506;&#1493;&#1512; &#1491;&#1493;&#1495;&#1493;&#1514; | /appeals | Appeals flow, separate from search. |
| &#1492;&#1513;&#1490;&#1512;&#1492; &#1513;&#1500;&#1497; | existing RoutinesPanel or profile subpage | Saved places/routines; reuse existing models. |
| &#1492;&#1514;&#1504;&#1514;&#1511;&#1493;&#1514; | existing logout | Clear session using existing auth. |

Desktop: brand, visible navigation, account menu. Mobile: compact header and accessible menu/bottom navigation; host actions role-gated. Do not expose restricted routes to driver role. Existing /host/camera remains unchanged.

## 4. Search screen: exact order and interaction contract (UX-03 to UX-09)

Visual reference: [desktop](ui-ux/search-desktop.svg), [mobile](ui-ux/search-mobile.svg). Start with existing SearchPage, AddressInput, ArrivalTimeField, RoutinesPanel, Map, LotCard/RecommendedLotCard and API client. Coordinate open pricing and search PRs before changing files.

| Order | Label | Control / behavior |
| --- | --- | --- |
| 1 | &#1488;&#1497;&#1508;&#1492; &#1514;&#1512;&#1510;&#1492; &#1500;&#1495;&#1504;&#1493;&#1514;? | Page title, single task focus. |
| 2 | &#1492;&#1510;&#1506;&#1492; &#1500;&#1508;&#1497; &#1492;&#1513;&#1490;&#1512;&#1492; &#1513;&#1500;&#1498; | Only if a matching saved routine exists; select or dismiss. Selection pre-fills origin, destination, departure and preferences; do not silently claim physical presence. |
| 3 | &#1504;&#1511;&#1493;&#1491;&#1514; &#1502;&#1493;&#1510;&#1488; | Independent address/coordinates state; current location, manual address, saved home/work if present, map pin. Explicit opt-in approximate internet location if configured. |
| 4 | &#1499;&#1514;&#1493;&#1489;&#1514; &#1497;&#1506;&#1491; | Address autocomplete, Hebrew/English, street+number, city or landmark. Choose provider result or map pin. Typed unresolved text is not resolved. |
| 5 | &#1514;&#1488;&#1512;&#1497;&#1498; &#1493;&#1513;&#1506;&#1514; &#1497;&#1510;&#1497;&#1488;&#1492; | Local calendar/time input, validated, defaults to a sensible current/future departure using existing product settings. |
| 6 | &#1513;&#1506;&#1514; &#1492;&#1490;&#1506;&#1492; &#1502;&#1513;&#1493;&#1506;&#1512;&#1514; | Auto traffic ETA when valid origin/destination/departure and authorized provider; editable. Distinguish automatic and manual. |
| 7 | &#1513;&#1506;&#1514; &#1506;&#1494;&#1497;&#1489;&#1514; &#1492;&#1495;&#1504;&#1497;&#1493;&#1503; | Local date/time and derived duration; explicit fixed exit versus preserve duration mode. Never allow nonpositive interval. |
| 8 | &#1512;&#1491;&#1497;&#1493;&#1505; &#1495;&#1497;&#1508;&#1493;&#1513; | Meter slider + numeric input; proposed initial 800m, bounds align backend (currently up to 5000m), exact radius enforced. |
| 9 | &#1502;&#1495;&#1497;&#1512; &#1502;&#1511;&#1505;&#1497;&#1502;&#1500;&#1497; &#1500;&#1499;&#1500; &#1492;&#1495;&#1504;&#1497;&#1492; | Optional nonnegative ILS total; convert to integer agorot exactly. Blank means no budget, zero means verified free only. |
| 10 | &#1505;&#1493;&#1490; &#1495;&#1504;&#1497;&#1492; | Segmented: &#1492;&#1499;&#1500; / &#1510;&#1497;&#1489;&#1493;&#1512;&#1497;&#1514; / &#1508;&#1512;&#1496;&#1497;&#1514;. No vehicle type selector in primary search. Preserve compatibility restrictions. |
| 11 | &#1495;&#1508;&#1513; &#1495;&#1504;&#1497;&#1492; | Primary submit. Validate inputs, resolve eligible provider, render results, retain form. |

### Origin and destination controls

- &#1502;&#1497;&#1511;&#1493;&#1501; &#1504;&#1493;&#1499;&#1495;&#1497;: browser geolocation on explicit user interaction; show loading and success accuracy if known. Distinguish denied, timeout, unavailable, insecure context, unsupported. Manual and map paths always remain available.
- &#1492;&#1489;&#1497;&#1514; &#1513;&#1500;&#1497; / &#1492;&#1506;&#1489;&#1493;&#1491;&#1492; &#1513;&#1500;&#1497;: only show saved locations that exist; choosing one means explicit departure address, not physical device location.
- &#1489;&#1495;&#1512; &#1489;&#1502;&#1508;&#1492;: opens map-selection mode with explicit target (origin vs destination), drag/move pin, &#1488;&#1513;&#1512; &#1502;&#1497;&#1511;&#1493;&#1501; and cancel. Do not overwrite other field.
- &#1502;&#1497;&#1511;&#1493;&#1501; &#1502;&#1513;&#1493;&#1506;&#1512; &#1500;&#1508;&#1497; &#1492;&#1488;&#1497;&#1504;&#1496;&#1512;&#1504;&#1496;: opt-in only, approximate IP lookup when provider configured. Display city/accuracy radius if supplied, require confirmation or correction. Reject private/loopback IP and spoofed headers; no arbitrary third-party IP lookup or hidden tracking. If unavailable, keep manual and map alternatives.
- Address autocomplete: debounce, minimum characters, loading, no results, provider error, keyboard arrows/Enter/Escape, correct focus. Confirm ambiguous result; no city-center substitution.
- &#1495;&#1513;&#1489; &#1494;&#1502;&#1503; &#1492;&#1490;&#1506;&#1492;: reuse Amazon Location Routes; calculate on explicit request and approved auto recalculation after meaningful input changes (debounced, server cost caps). No new paid API without approval. Ignore stale responses by request identity.
- &#1506;&#1512;&#1493;&#1498; &#1497;&#1491;&#1504;&#1497;&#1514; and &#1495;&#1494;&#1493;&#1512; &#1500;&#1495;&#1497;&#1513;&#1493;&#1489; &#1488;&#1493;&#1496;&#1493;&#1502;&#1496;&#1497;: manual arrival never overwritten by late route response. When duration mode selected, ETA changes preserve duration; fixed exit mode retains exit or reports invalid range. Times stored UTC, displayed Asia/Jerusalem; test DST and midnight.
- If location or route fails, show actionable localized error and continue search with resolved destination and explicit manual arrival. No fake ETA.

### Results and map (UX-10)

Public: show up to three recommended lots from canonical search/ranking response. Separate section for eligible private/commercial listings; when only one type selected, render only that type. Public lot card: name, verified address when present, map marker, current availability and source/freshness, driving and walking durations separately, candidate parking arrival and final destination arrival, full-stay quote and calculation status, short recommendation reason. Display unknown price outside confirmed budget results or in clearly separate section, never 0 unless verified free. Status labels: &#1508;&#1504;&#1493;&#1497; / &#1502;&#1511;&#1493;&#1502;&#1493;&#1514; &#1502;&#1506;&#1496;&#1497;&#1501; / &#1502;&#1500;&#1488; / &#1505;&#1490;&#1493;&#1512; / &#1500;&#1488; &#1497;&#1491;&#1493;&#1506;. Mark stale data and distinguish current observation from future estimate; no unvalidated forecast probability. A ranking score is not availability probability.

Buttons: &#1492;&#1510;&#1490; &#1514;&#1506;&#1512;&#1497;&#1508;&#1497;&#1501; &#1493;&#1508;&#1512;&#1496;&#1497; &#1495;&#1504;&#1497;&#1493;&#1503; expands verified tariff rules, source and quote assumptions; if unsupported show &#1488;&#1497;&#1503; &#1502;&#1497;&#1491;&#1506; &#1502;&#1488;&#1493;&#1502;&#1514; &#1506;&#1500; &#1492;&#1502;&#1495;&#1497;&#1512;. &#1504;&#1493;&#1493;&#1496; &#1500;&#1495;&#1504;&#1497;&#1493;&#1503; opens existing navigation to selected lot coordinates; no public reservation. Clicking card/marker selects matching stable ID and highlights it. Never use straight-line distance as a measured walking duration.

Private card: actual verified listing images if available (neutral illustration if absent, labelled), approximate address until permitted, distance, available time window, price total, vehicle/access limits, eligibility, details and request/booking action. Button &#1513;&#1500;&#1495; &#1489;&#1511;&#1513;&#1514; &#1492;&#1494;&#1502;&#1504;&#1492; only when approval workflow implemented; &#1492;&#1494;&#1502;&#1503; &#1495;&#1504;&#1497;&#1492; for existing approved instant inventory only, after quote and explicit confirmation. Never expose sensitive exact access instructions before authorization. Separate status badges and explain booking mode.

## 5. Booking requests and owner management (UX-11 to UX-13)

Visual reference: [host requests](ui-ux/host-requests.svg). Existing HostPage, MyBookingsPage, BookingPage, ListingCard and marketplace APIs are starting points. Verify business policy and actual backend before implementation.

### Requests

Owner request list ordered by created_at ascending (stable tie-breaker ID); tabs waiting, confirmed, declined/cancelled, history. Display request identity, authorized requester information, received timestamp, requested interval, quote, listing, status. Never display another user's requests. Pending states are not reservations unless actual hold policy applies.

| Control | Backend / state contract |
| --- | --- |
| &#1488;&#1513;&#1512; &#1489;&#1511;&#1513;&#1492; | Pending only. Confirm with atomic overlap validation, idempotency, owner authorization; on conflict explain and refresh. No double booking. |
| &#1491;&#1495;&#1492; &#1489;&#1511;&#1513;&#1492; | Pending only. Confirm optional reason if implemented; record status and show requester; no inventory mutation unless hold released. |
| &#1492;&#1514;&#1495;&#1500; &#1513;&#1497;&#1495;&#1492; | Open authorized booking/request-specific conversation only if real service exists; otherwise do not expose active button. |
| &#1489;&#1496;&#1500; &#1492;&#1494;&#1502;&#1504;&#1492; | Eligible active reservation only; confirmation dialog and actual cancellation policy; release interval transactionally if appropriate. |
| &#1492;&#1505;&#1512; &#1502;&#1492;&#1514;&#1510;&#1493;&#1490;&#1492; | Archive/hide terminal request for that user; preserve history and audit. Do not delete active transactions. |

Driver screen displays matching request lifecycle and allowed actions. Proposed lifecycle PENDING -> CONFIRMED or DECLINED/CANCELLED/EXPIRED; active bookings have existing lifecycle. Use canonical backend states or explicit mapping, not invented local status. Payment remains existing approved mock unless owner changes scope. User sees confirmed status only after backend confirmation.

### Owner calendar

Calendar modes &#1497;&#1493;&#1501; / &#1500;&#1497;&#1500;&#1492; / &#1495;&#1493;&#1491;&#1513;; actual date range + legend (available, pending/held, booked, blocked). Select calendar interval then show side panel with dates, package and rate. Controls &#1492;&#1490;&#1491;&#1512; &#1494;&#1502;&#1497;&#1504;&#1493;&#1514; &#1495;&#1491;&#1513;&#1492;, &#1506;&#1512;&#1493;&#1498; &#1514;&#1506;&#1512;&#1497;&#1508;&#1497;&#1501;, &#1495;&#1505;&#1493;&#1501; &#1514;&#1488;&#1512;&#1497;&#1499;&#1497;&#1501;, &#1513;&#1502;&#1493;&#1512; &#1513;&#1497;&#1504;&#1493;&#1497;&#1497;&#1501;, &#1489;&#1496;&#1500;. Preserve confirmed bookings, reject invalid intervals or unauthorized changes, no overlap races. Use Jerusalem local display and UTC intervals; explicit day/night boundary rules, not guessed. Save result based on server response; retry on failure. Existing legal rental eligibility restrictions remain enforced.

## 6. Saved places and routines (UX-14)

Visual reference: [routines and appeals](ui-ux/routines-appeals.svg). Reuse user/routine services. User-defined home/work and optional custom location; add/edit/remove with consent. Routine includes origin, destination, days, departure time, parking duration, optional radius/budget, enabled status. Controls &#1492;&#1493;&#1505;&#1507; &#1513;&#1490;&#1512;&#1492;, &#1506;&#1512;&#1493;&#1498;, &#1492;&#1513;&#1489;&#1514;, &#1502;&#1495;&#1511;, &#1492;&#1513;&#1514;&#1502;&#1513; &#1489;&#1502;&#1505;&#1500;&#1493;&#1500; &#1492;&#1511;&#1489;&#1493;&#1506; &#1513;&#1500;&#1497;. Only suggest relevant routine near local departure window; dismiss without deleting. Example: Thu 15:50 suggestion for 16:00 commute. Do not log actual movement or automatically submit location without consent. Optional history-based personalization is opt-in and must allow deletion; no model required for deterministic matching.

## 7. Legal appeal interface (UX-15 to UX-17)

Existing AppealsPage and extraction provider are starting point. Scope initial flow to Tel Aviv-issued parking tickets. Do not change legal authority or deadlines without verifying official sources.

Step 1 Upload: &#1492;&#1506;&#1500;&#1492; &#1510;&#1497;&#1500;&#1493;&#1501; &#1488;&#1493; PDF &#1513;&#1500; &#1492;&#1491;&#1493;&#1495;. File validation, progress, retry and manual entry fallback; only authorized formats and size; safe duplicate handling opens existing matching appeal, preserves user corrections.
Step 2 Review all 11 extraction fields: ticket_number, authority, violation_date, violation_time, violation_reason, violation_code, vehicle_plate, location, amount, inspector_note, payment_deadline. Authority inferred and validated, not an arbitrary municipality selector. User can correct extracted data; highlight missing and uncertain fields. Do not overwrite edits after late extraction.
Step 3 Facts and evidence: &#1502;&#1492; &#1511;&#1512;&#1492;? (facts, not automatic legal assertion), &#1492;&#1493;&#1505;&#1507; &#1512;&#1488;&#1497;&#1493;&#1514; (actual attachments only). Legal retrieval uses verified jurisdiction-specific law, effective dates and procedures. No invented grounds or deadlines. Ask clarifying question or abstain if inadequate.
Step 4 Draft: &#1504;&#1514;&#1495; &#1488;&#1514; &#1492;&#1491;&#1493;&#1495; &#1493;&#1492;&#1499;&#1503; &#1506;&#1512;&#1506;&#1493;&#1512; with loading and visible failure states, &#1506;&#1512;&#1493;&#1498; &#1496;&#1497;&#1493;&#1496;&#1492;, &#1513;&#1502;&#1493;&#1512; &#1496;&#1497;&#1493;&#1496;&#1492;, &#1492;&#1506;&#1514;&#1511; &#1506;&#1512;&#1506;&#1493;&#1512; / download only if implemented. Hebrew-only letter, no inline English source tags; separate review panel with official sources. Name/ID only from authorized stored profile or explicit input. No automatic external submission. Do not include a generic "how to submit" section in the primary UI. Preserve user control.
Step 5 Existing draft/list: statuses extracted, needs review, draft ready, manually handled; no fabricated submitted status. Personal ticket/document data not in logs or public issues.

## 8. Shared state matrix (UX-18)

| State | UI behavior |
| --- | --- |
| Initial | Clear heading, visible required labels, no fake results. |
| Loading | Disable only conflicting action; text progress with aria-live, preserve manual alternatives. |
| Validation error | Inline field message and focus first invalid control; retain values. |
| Success | Render actual backend result, status and next action; do not claim a reservation from search. |
| Empty | Differentiate no matches vs unknown data; suggest explicit filter change, never change constraints silently. |
| Partial failure | Preserve successful source results, show provider-specific limitation and retry. |
| Offline / server unavailable | No fabricated cached live data; show last-update time if legitimate; manual options where possible. |
| Stale async | Discard response for outdated origin, destination, time, filters or selected record. |
| Permission denied | Explain permission, offer manual/map, optional consented approximate IP. |
| Destructive action | Confirm, authorize on server, disable duplicate submission, report actual result. |

## 9. Implementation order, targets and acceptance evidence

| Design ID | Work | Existing NEXT tasks |
| --- | --- | --- |
| UX-01/02 | Shared tokens and shell, RTL/mobile/a11y | NEXT-016,045,046 |
| UX-03/04/05 | Origin, address, map | NEXT-009,010,011 |
| UX-06/07/08/09 | ETA, time window, budget/radius/type, form validation | NEXT-013,014,017 |
| UX-10 | Public/private result cards and selected map | NEXT-015,016,018 |
| UX-11/12/13 | Request lifecycle, owner list/calendar, booking states | NEXT-045,046,047,058; scope review before adding new marketplace workflow |
| UX-14 | Saved locations/routines and preferences | NEXT-031 through 036 |
| UX-15/16/17 | Upload, field review, facts/evidence, legal draft | NEXT-037 through 044 |
| UX-18 | State matrix and accessible error handling | NEXT-049,052,058 |
| UX-19 | Local visual and E2E acceptance | NEXT-018,053,058,059 |

UX IDs are acceptance references, not new independent progress units. Preserve canonical 60-task denominator. For every feature: check current code and claims in #59; implement backend contract first where necessary; add localized UI strings and reusable component; test accessible interaction; run targeted/full checks; review by other agent; record evidence in #59. Do not redesign unrelated pages, add duplicate API endpoints or bypass business logic. If mockup and real capability conflict, report the gap and implement safely or withhold control. No new PR merge without owner authorization.

Acceptance scenarios: keyboard-only navigation; 390px mobile / 1440px desktop / 320px edge; route with device or manual origin; denied GPS then map; optional consented approximate IP; automatic ETA preserves duration, manual override survives stale response; unknown price not zero or in confirmed budget; no live claim for stale/unknown data; public navigation vs private booking; owner accept race cannot double-book; calendar edits preserve bookings; routine consent; duplicate appeal upload, all 11 fields, correction and grounded Hebrew draft; provider failure handling. Use actual browser captures and test logs for implemented UI, not the fictional reference images. Record screenshot paths and commit/CI links, no private data in screenshots.

## 10. Agent startup prompt

Read this spec, tokens, the HTML prototype and SVG images (visual references). Reconcile against the current repo and issue #59. Claim the next unblocked related NEXT/UX task. Implement in the existing React app with shared design primitives and real service contracts, not as a new disconnected demo. Test exact screen states, mobile/desktop, errors and role/ownership. Post actual evidence, gaps and next task. Continue feasible work; no merge/deploy/new paid services or scope changes without approval.
