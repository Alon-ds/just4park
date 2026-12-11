# Proposed legal-source maintenance policy

**Status:** operational design proposal only; no job or watcher installed.

## Cadence

- **Weekly:** check official municipality procedure pages and relevant official legal record metadata for changed URLs, text, notices and publication updates. This flags changes only; it does not approve or activate them.
- **Monthly:** search for newly published full judicial decisions through authorized official access and approved licensed resources. Record exact search scope, dates, filters and access basis; do not infer that unlocated decisions do not exist.
- **Event driven:** monitor official gazette, Knesset amendment records, commencement/postponement instruments and municipal council publication notices after a known legislative change.
- **Before each user-facing deadline:** refresh the applicable official procedure page and verify the exact notice class and receipt/filing trigger from approved sources.

## Change handling

1. Fetch from official canonical source using an approved, documented access method.
2. Save a new immutable original version and compute SHA-256, byte length, MIME type and retrieval timestamp.
3. Compare normalized text and document metadata against the last version. Produce a diff and identify affected provisions/categories/effective dates.
4. Mark changed source `pending_review`; do not keep the old version as current or activate the new one automatically. Preserve historical version for date-specific cases.
5. Route substantive changes to qualified counsel; record reviewer, decision, reasons, scope and effective interval.
6. Update retrieval indexes only after approval; retain index build ID and rollback target.
7. Issue a monthly human-readable report: sources checked, changed, failed to retrieve, pending review, approved/superseded, and coverage limitations.

## Outcome learning

Appeal outcomes may be used for aggregate quality analysis only after a lawful basis, explicit authorization, minimization/anonymization, retention policy, and independent privacy/legal review. Do not train on private user appeals or feed case outcomes back into source authority ranking without permission. Keep public legal authority data separate from user-case outcomes.

## Failure behavior

On source fetch failure, hash mismatch, missing version date, approval expiry, conflicting official text, or inaccessible decision feed, flag the source and block new legal propositions dependent on it. Preserve known historic text for historical review with its date and status; do not present it as current law.
