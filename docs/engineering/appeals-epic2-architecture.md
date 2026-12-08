# Appeals Epic 2 — Integration Architecture (APP-204)

## Pipeline Overview

```
Upload → Extract (Bedrock) → Classify → Identify Authority → Load Rules → Questionnaire → Draft → Approve → Autofill → User Submit
                               ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
                               Epic 2 scope (this document)
```

## Data Flow

### 1. Post-Extraction Hook

After `extract_fields()` returns the ticket fields dict, the pipeline
calls classification before transitioning to `EXTRACTED` status:

```python
fields = await extraction.extract_fields(content_type, data)
classification = classify_fine(fields)
authority_key = normalize_authority(
    _field_value(fields, "authority") or _field_value(fields, "issuing_body")
)
```

The `Classification` result (fine_type, confidence, evidence) and
`authority_key` are stored on the `Appeal` row for downstream use.

### 2. Authority Support Check

```python
support = AUTHORITY_SUPPORT.get(authority_key)
if support and support.supported:
    rules = load_rules(authority_key)   # loads from rules/{authority}.md
    # proceed to questionnaire with authority-specific rules
else:
    # inform user: unsupported municipality, manual appeal only
```

### 3. Knowledge Base → Questionnaire

Rules loaded from `rules/tel_aviv.md` (keyed by `[section-id]`) feed
the questionnaire engine. Each rule section maps to question selection:

| Rule Section     | Drives                                        |
|------------------|-----------------------------------------------|
| `tlv-route`      | Submission channel selection                   |
| `tlv-fine-types` | Fine-specific question branches                |
| `tlv-deadline`   | Deadline warning if >80 days since violation   |
| `tlv-required-docs` | Document upload prompts                     |
| `tlv-scooter`    | Scooter-specific questions when type=scooter   |

### 4. Classification → Drafting Context

The drafting service receives:
- `classification.fine_type` — selects the appeal template tone
- `authority_key` — selects procedure references
- `rules` dict — grounding context for RAG (prevents hallucinated legal refs)
- User answers from the questionnaire

## Schema Changes

New columns on `appeals` table (future migration):

```sql
ALTER TABLE appeals ADD COLUMN fine_type VARCHAR(30);
ALTER TABLE appeals ADD COLUMN fine_type_confidence FLOAT;
ALTER TABLE appeals ADD COLUMN authority_key VARCHAR(50);
```

These are nullable — older appeals without classification still work.

## Module Boundaries

| Module              | Responsibility                          | Depends On      |
|---------------------|-----------------------------------------|-----------------|
| `extraction.py`     | Ticket image → structured fields        | Bedrock         |
| `classification.py` | Fields → fine_type + confidence         | (pure logic)    |
| `rules.py`          | Authority normalization + rule loading  | `rules/*.md`    |
| `appeals.py`        | Orchestration, state machine            | all of the above|
| `drafting.py`       | AI-generated appeal letter              | rules, fields   |

Classification and rules are pure functions with no I/O — they run
synchronously and are fully testable without mocks.

## Confidence Thresholds

| Confidence | Action                                        |
|------------|-----------------------------------------------|
| >= 0.90    | Auto-select fine type, show to user            |
| 0.70-0.89  | Suggest fine type, ask user to confirm         |
| < 0.70     | Ask user to select fine type manually          |
| 0.0        | Insufficient data — request more information   |

## Error Handling

- Unknown authority: proceed with generic appeal template, warn user
- Unknown fine type: ask user to classify manually
- Classification with low confidence: surface evidence string to user
- Missing violation_code AND violation_reason: `UNKNOWN` type, prompt user
