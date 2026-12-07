# Canonical 5199 reconciliation

- Product baseline: 8916772281; branch head before reconciliation: 59ba8f140dde5b680cd5e1a1ab21d2a99910c5dc.
- Main incorporated as second parent: 73b2bfda6225138b5445bad86920a385615cebf0.
- Retain advanced Search V2, navigation state, comparison, API schemas, verified tariff registry, modern dependencies/lockfile and tests. The older GET quote endpoint delegates to the same verified pricing implementation. Main's 22 already-merged destinations are preserved as-is; no new destination changes or replacement.
- Keep main's deployment safety workflow, scripts, coordination and product docs. No deployment executed. Retain cloud-readiness appendix from baseline.
- Preserve main's browser CI gate using a test adapted to the canonical POST contract; retain advanced browser configuration and additional tests.
- Exclude tracked local agent worktrees, local OCR images and browser run artifacts. Do not import them into the canonical tree.
- Use host port 5433 in example config to match Docker Compose. Tests must use a disposable test database, never runtime data.
- Full CI, independent review, local migration and live-browser acceptance remain required. No production readiness claim. Draft-listing integration remains separate pending migration and application review.
