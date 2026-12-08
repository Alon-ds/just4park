# Appeals frontend and API journey audit

Date: 2026-12-08. Static contract review only; no browser/E2E run.

## Implemented flow visible in source

The React `/appeals` page calls list, upload, get, update fields, update answers, generate/edit/approve draft, prepare autofill, mark submitted, read/delete document, and cancel APIs. The page exposes eleven field controls, status/review questions, deadline, draft and user-controlled submission states. Vite maps `/api/appeals` to port 8005. API routes are under `/v1/appeals` and require current-user dependency except the demo form/meta paths.

## Verification gaps

No actual browser run verified RTL, mobile, accessibility, duplicate requests, race behavior, refresh recovery, console errors or network errors. No screenshot captured. Existing `frontend/e2e/journeys.spec.ts` only asserts that uploading with extraction disabled does not silently submit. API backend tests cover more lifecycle behavior than current observed E2E.

## Contract observations

Backend `FieldsUpdate.ticket_number` requires 5–15 digits, and frontend strips non-digits. Both preserve string representation. API exposes nullable deadlines and separate payment deadline field. Current API does not expose legal notice classification or receipt date.
