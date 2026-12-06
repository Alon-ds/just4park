# Implementation roadmap

This marketplace program is separate from the existing NEXT-001..060 board. Do not count its phases as completed NEXT tasks or overwrite prior trackers. Coordinate each focused PR on issue #59 and check file overlaps.

1. Audit and design (this PR): baseline, contracts, state machines, risk register.
2. Verification foundation and host navigation: provider abstraction, safe host onboarding, server authorization, draft-only listings.
3. Listing publication and media: administrative rental-right approval, public/private fields, safe image pipeline.
4. Availability and pricing: single calendar engine, recurring and 30-day protected windows, immutable accepted offer/quote amounts.
5. Human messaging and FIFO requests: persistent inbox, versioned offers and audit.
6. Atomic approval and holds: listing and driver concurrency guards, database exclusion constraints, payment attempt state; keep public flow flagged off until proven.
7. Provider payment confirmation, outbox, recovery and notifications.
8. Driver integration, reviews, subscriptions and earnings after transaction correctness.
9. Security, load, full E2E, AWS readiness and release review. No deployment or merge without owner approval.

The first code increment should close the active-listing declaration loophole with draft/publish gates, but its exact migration and compatibility behavior need an isolated design review before implementation. Do not introduce the booking request UI while direct confirmation can bypass host approval.
