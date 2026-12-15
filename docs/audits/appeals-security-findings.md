# Appeals security and privacy findings

Date: 2026-12-08. Authorized local static review only; no production or third-party testing.

## Positive controls observed

- Each appeal API action obtains an owned appeal before mutation/read.
- Uploaded documents are size-limited, MIME and signature checked, encrypted with Fernet, and purged after 90 days; production requires an encryption key.
- Ticket identity uniqueness and draft versioning have database constraints.
- Autofill requires explicit confirmation and approval hash; final municipal submit is user-controlled.
- Personal identity number used for autofill is not stored in appeal state according to test assertion.

## Findings

| Severity | Finding | Evidence / impact | Remediation |
|---|---|---|---|
| High | Legal deadline is hard-coded and unverified | 90 days from violation date is rendered in review and draft; could cause missed statutory deadlines | Disable deadline calculation/claim until legal sources, notice type, receipt/service date, effective dates and independent review are modeled |
| Medium | Extraction response is not structurally validated | `_clean` stringifies arbitrary values and confidence is coerced/clamped; malformed but parseable content may surface misleading values | Validate exact object/schema, types, date/time/amount formats and field bounds; regression tests |
| Medium | No explicit document malware/content decoder validation evidenced | Magic bytes do not establish a valid safe image/PDF; downstream parser/model may reject crafted payloads | Add isolated content parsing/decoder limits and PDF/image bomb controls; ensure no filesystem path use |
| Medium | Runtime provenance is ambiguous | Historical 181xx containers and active-root host processes coexist; active service source/database not confirmed | Establish source-SHA and project-label gate before runtime tests; don't use historical runtime under current policy |
| Low | Extraction failures are intentionally returned as manual entry | Clear values are logged, exception contents are not; extraction problem states are exposed via fields | Confirm user-facing error copy and avoid presenting model failure as successful extraction |

No confirmed SQL injection, BOLA, XSS, CSRF, CORS, secret exposure, or cross-user document leak was demonstrated. Those attack surfaces were not dynamically tested, so absence is not established. No reproduction exploit was run.
