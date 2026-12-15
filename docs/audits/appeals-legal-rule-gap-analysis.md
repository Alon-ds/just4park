# Appeals legal rule coverage and gaps

Date: 2026-12-08. This is a code audit, not legal advice or source verification.

## Current model

The code has separate issuing-authority normalization, user-selected appeal ground, static rule text, violation date, and payment deadline. It does not separately model notice type/classification, legal procedure, receipt/service date, rule effective date, or source verification status. `payment_deadline` is distinct from the appeal deadline.

`check_deadline()` unconditionally calculates 90 days from `violation_date`. The rules corpus says it is sample guidance and that current law/official websites must be verified. The draft cites that general rule and presents its calculated date. Thus legal deadline output is not sufficiently grounded for production use and must be disabled pending independent legal review.

Authority corpus covers Tel Aviv, Jerusalem, Haifa, and Ramat Gan. Rules are static Markdown and provide no machine-readable verification date, effective interval, source URL, official source evidence, or reviewer. Classification is based on user-selected ground and limited keyword matches; public-transport, scooter, e-bike, administrative-fine, and municipal-enforcement notice distinctions were not found in the current code inspected.

## Tests present

Tests cover deadline statuses, passed-deadline blocking, and that printed payment deadline is not used as the appeal deadline. Missing receipt date is not represented as an input. Boundary/effective-date/legal procedure tests are absent in inspected Appeals tests.

## Source verification status

Official Tel Aviv, Knesset and 2026 legal amendments listed in the request were not browsed or verified in this audit. No legal rule should be activated based on this report. Required review: official law text and authority procedure; classify ticket and notice types; verify service/receipt rules, extensions, transition dates, and effective dates; two-person independent legal/engineering review; add source URL, retrieval date, effective interval and reviewer to every enabled rule.
