# State machines and invariants

Listing: draft -> pending verification -> active; active <-> paused; rejected, suspended and archived are explicit reviewed outcomes. Only active and fully verified listings appear in public search. A role alone never publishes a listing.

Request: pending -> negotiating -> host approved -> payment pending -> confirmed -> in use -> completed. Pending/negotiating may expire or be rejected. Approval creates a bounded hold only after all eligibility and overlap checks. An offer version must be accepted by the driver before approval uses its price. An older conflicting request remains first in FIFO display; approving a newer one requires an audited override.

Hold: active -> confirmed or expired/released. Payment: pending -> succeeded, failed, or refund pending/refunded, with provider events idempotently applied. A late success after expiration must follow a recovery/refund path; it must not silently confirm a conflicting reservation.

At each transition, PostgreSQL booking and protected access intervals are authoritative. Search and calendar derive availability by subtracting blocks, active holds, confirmed and in-use intervals, and buffers from permitted windows. Cancellation releases only its own reservation intervals, preserving unrelated owner blocks. A driver's protected intervals cannot overlap across hosts. All times are timezone-aware UTC in storage and Asia/Jerusalem in display; local DST ambiguity must be resolved explicitly before persistence.
