# Host marketplace product requirements

Status: proposed implementation design, 2026-12-06. Source: owner-provided Host Marketplace Master Engineering Program V2.0.

The product lets verified private and business hosts rent individually bookable spaces through a Hebrew-first, mobile-first, RTL experience. Drivers request a defined access interval; hosts review requests in a human conversation and approve manually. Publication requires verified identity, approved rental rights, accepted terms, complete listing data, price, and availability. Driver verification precedes booking completion.

The host inbox is the landing page after onboarding. Pending requests sort by server creation time regardless of message activity. An explicit override is audited. A monthly rental covers 30 consecutive local calendar days, either continuously or through enumerated recurring access windows. Commercial availability and physical occupancy have separate meanings.

Success requires one authoritative reservation state to drive calendar, search, payment, and request UI. Conflicting spaces for one driver and conflicting drivers for one space must be rejected atomically. Charges and production publication stay disabled until payment, verification, and concurrency paths pass isolated PostgreSQL and end-to-end tests. Manual ticket appeal submission and existing public lot, navigation, and AI behavior remain intact.

Unresolved before production: identity and rental-right review provider, payment provider and settlement terms, cancellation policy, tax treatment, retention periods, business staff authority, and exact plan prices. These are configuration and policy decisions, not values to invent in code.
