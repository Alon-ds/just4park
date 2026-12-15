# Source and review policy
- Primary: official statutory publication and amendments; check consolidation against official publication. Distinguish legal text, guidance, municipal policy and judgments.
- Record source_id, canonical URL, document type, jurisdiction, provision, publication date, effective_from/to, retrieval date, content hash, review status, reviewer, scope, authority level and supersession links.
- Lifecycle: discovered -> parsed -> verified -> approved -> active. Only approved, applicable excerpts enter legal drafting. Preserve historical versions. Never auto-activate changed legal rules.
- Match substantive rules to event date; procedural rules to applicable notice, receipt, filing date and transitional provisions. If unknown, flag rather than guess.
- Full judgments only for legal citations: verify case number, court, date, facts, holding, outcome, precedential weight and later treatment. Include rejected and successful cases. Internet anecdotes and law-firm blogs are discovery leads only; respect licensing and privacy.
- Public knowledge and private case files must remain separate. No public index of user identifiers or uploaded notices. No outcome training without explicit permission.
- Store public originals/versioned manifests in authorized S3; use existing retrieval stack before new paid resources. Maintain source hashes and review diffs. Weekly source check is a proposed cadence, not an installed job.
