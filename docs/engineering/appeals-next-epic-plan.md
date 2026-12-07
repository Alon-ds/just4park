# Appeals System — Next Product Epic Technical Plan

## Overview

After stabilizing the extraction pipeline (Bedrock integration, credential
lifecycle, test infrastructure), the next epic builds the full appeals
workflow from classification through user-controlled submission.

## Feature Breakdown

### 1. Fine Classification and Municipality Identification

**Goal**: Automatically identify the issuing authority and fine type from the
extracted fields.

- Extend `normalize_authority()` with a comprehensive Hebrew municipality
  mapping (100+ authorities: cities, regional councils, national bodies).
- Add a `fine_type` classifier: parking, traffic, public transport, scooter,
  construction zone — driven by `violation_code` and `violation_reason`.
- Use the classification to select the correct appeal procedure.

**Files**: `services/appeals_service/services/rules.py`,
new `services/appeals_service/services/classification.py`

### 2. Procedure-Specific Knowledge Base

**Goal**: RAG-backed knowledge of appeal procedures per municipality.

- One Markdown file per municipality in `data/appeals/procedures/`.
- Content: appeal deadlines, submission channels (web form, fax, email,
  physical mail), required documents, success criteria, relevant law sections.
- Embed with `pgvector` using the existing embedding pipeline.
- Query at draft time to ground the AI response in actual procedure.

**Files**: `data/appeals/procedures/*.md`,
`services/appeals_service/services/knowledge.py`

### 3. Dynamic Questionnaire

**Goal**: Ask the user only the questions relevant to their specific case.

- Replace the static question list with a rule engine keyed on
  `(authority, fine_type, ground)`.
- Questions adapt based on previous answers (conditional branching).
- Track which questions are blocking vs. informational.
- Schema: `QuestionRule` table with authority/type/ground filters.

**Files**: `services/appeals_service/services/questionnaire.py`,
new Alembic migration for `question_rules` table

### 4. AI-Generated Appeal Drafting

**Goal**: Generate a legally-informed appeal letter in Hebrew.

- Use Bedrock (Claude) with RAG context from the knowledge base.
- Input: extracted fields, user answers, procedure rules, ground.
- Output: structured Hebrew appeal letter with legal references.
- Confidence scoring on each claim in the draft.
- Never fabricate legal citations — only reference indexed procedures.
- User reviews and edits before any submission.

**Files**: `services/appeals_service/services/drafting.py` (extend existing)

### 5. Supporting Documents

**Goal**: Allow users to attach evidence photos and documents.

- Extend the existing `storage.py` to handle multiple documents per appeal.
- Types: photos of the scene, payment receipts, disability permits, maps.
- Encrypted at rest (existing Fernet infrastructure).
- Automatic expiry after appeal resolution.

**Files**: `services/appeals_service/services/storage.py`,
new Alembic migration for `appeal_documents` table

### 6. Municipality Form Adapters

**Goal**: Map internal appeal data to each municipality's specific form format.

- Adapter interface: `FormAdapter.fill(appeal, fields, answers, draft)`.
- Implementations per municipality: Tel Aviv (web form), Jerusalem (web form),
  Haifa (email), national (fax/mail).
- Each adapter produces a form-filling instruction set for Playwright.

**Files**: new `services/appeals_service/adapters/` directory,
one module per municipality

### 7. Playwright Authorized Autofill

**Goal**: Automate form filling in the user's browser.

- Extend the existing `scripts/autofill_appeal.py` with per-adapter logic.
- Playwright navigates to the municipality's appeal form.
- Fills fields from the adapter output.
- **Stops before submission** — the user reviews and submits manually.

**Privacy**: Playwright runs locally, never on a server. The user's
credentials for the municipality site are never stored or transmitted.

**Files**: `scripts/autofill_appeal.py` (extend),
`services/appeals_service/adapters/*.py`

### 8. Human CAPTCHA Verification

**Goal**: Handle CAPTCHAs on municipality forms.

- Detect CAPTCHA presence in the Playwright session.
- Pause automation and present the CAPTCHA to the user.
- User solves the CAPTCHA manually.
- Resume automation after solution.
- Never use CAPTCHA-solving services.

**Files**: `scripts/autofill_appeal.py` (extend)

### 9. Browser Session Pause and Resume

**Goal**: Allow the user to interrupt and resume the autofill process.

- Save Playwright browser state (cookies, storage) to encrypted local file.
- Resume from saved state within a configurable timeout (default 30 min).
- Clear state after submission or timeout.

**Files**: `scripts/autofill_appeal.py` (extend)

### 10. User-Controlled Final Submission

**Goal**: The user, not the system, clicks "Submit".

- Autofill completes → Playwright pauses on the submission page.
- User reviews all filled fields in their actual browser.
- User clicks the submit button themselves.
- System detects submission success/failure from the resulting page.

**This is a hard product requirement**: Just4Park never submits on
behalf of the user. The disclaimer is already in the API response.

### 11. Submission Receipt Tracking

**Goal**: Track the outcome of submitted appeals.

- After user submission, capture the confirmation page/reference number.
- Store in `submission_reference` field (already in schema).
- Track status: submitted, acknowledged, accepted, rejected, pending.
- Optional: periodic status check for municipalities with online tracking.

**Files**: `services/appeals_service/services/submission.py`,
extend existing `appeals.py`

## Implementation Order

```
Phase 1: Classification + Knowledge Base (2-3 weeks)
Phase 2: Dynamic Questionnaire (1-2 weeks)
Phase 3: Improved Drafting with RAG (2-3 weeks)
Phase 4: Supporting Documents (1 week)
Phase 5: Municipality Adapters — Tel Aviv first (2-3 weeks)
Phase 6: Playwright Autofill + CAPTCHA + Pause/Resume (3-4 weeks)
Phase 7: Submission Tracking (1 week)
```

## Prerequisites

- Stable Bedrock extraction (current epic ✅)
- Working test infrastructure (current epic ✅)
- Credential lifecycle solution (current epic — needs IAM Role for production)
- Municipality procedure research (product team)
- Legal review of appeal letter templates (legal)

## Risk Mitigations

- **Municipality form changes**: Adapters must be versioned and tested against
  live forms. A form change breaks the adapter, not the user's data.
- **Credential expiry during autofill**: The local Playwright session uses
  the user's own browser credentials, not AWS credentials.
- **Legal liability**: The disclaimer is non-negotiable. The system assists
  but never acts on behalf of the user.
- **Cost**: Bedrock inference is bounded by the existing per-process budget.
  RAG embedding is a one-time cost per procedure document.
