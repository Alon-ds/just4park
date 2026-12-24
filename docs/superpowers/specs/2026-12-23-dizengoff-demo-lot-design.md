> Superseded by [the Dizengoff 95 demo lot design](2026-12-23-dizengoff-95-demo-lot-design.md): the lot is a database record, not a client-side injection.

# Dizengoff Square demo lot (design, short)

## Intent
The demo needs the "neighbourhood lot" simulation (500 spots, live or recorded counts) to appear as a real municipal-style public lot on the search map and in the recommendations list, at Dizengoff Square. Next step (out of scope here): connect a real camera.

## Goals
- A demo lot "חניון שכונתי (הדמיה)", address Dizengoff Square, fixed coordinates, injected client-side into search results (map marker + recommendations).
- Counts (free of total) come from the existing simulation: live CV poll (`/v1/cv/spots/lots`), falling back to the recorded timeline loop.
- Displayed as a public municipal lot: standard status colours (no new colour, not the blue PRIVATE marker).
- One shared status rule for any lot with exact counts: free > 25% of capacity = AVAILABLE, 0 < free <= 25% = LIMITED, free = 0 = FULL. Update `gate_counter.py` (LIMITED_RATIO 0.9 occupied -> 0.75) and its tests to the same rule.
- Recommendations card shows the number: "312 פנויות מתוך 500 (62% פנוי)". Map shows the status.

## Non-goals / anti-goals
- No database lot, no seed, no backend search/ranking change, no gate-camera lot link.
- No new marker colour. No change to non-count lots (forecast thresholds stay).

## Approaches
- A (chosen): client-side demo lot fed by the existing simulation. Cheap, matches "still a demo", count source is one swappable function for the real camera later.
- B: virtual lot served by public_lots_service. Cleaner for the camera, but touches ranking and many tests; rejected as premature.
- C: seeded DB lot driven by gate simulation. Rejected by the owner.

## Calls made by me (check these)
- 25% threshold; percentage shown is percent FREE.
- Demo lot is always added to lot searches (not filtered by distance) so the demo always shows it; Dizengoff Square coordinates approx 32.0780, 34.7745.

## Left to the builder
File layout, hook for polling/recorded fallback, tests.
