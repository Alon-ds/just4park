# Appeals extraction quality and benchmark plan

Date: 2026-12-08.

## Current implementation

The service requests eleven string-or-null values with confidence, preserves ticket numbers as strings (including leading zeroes), validates ticket number shape, known authority, ISO violation dates, future dates, and amount digits. Unreadable/missing model output is mapped to uncertain fields and allows manual correction. Uploads allow JPEG, PNG, WebP, and PDF at up to 10 MiB and perform MIME/magic validation.

No 20-ticket synthetic dataset or ground truth benchmark exists in the inspected tree. No model accuracy, latency, or cost result is claimed. Existing fixture bytes are minimal test headers and are not representative ticket documents.

## Gaps

- Add regression cases for leading-zero ticket numbers, Hebrew/mixed text preservation, null and empty outputs, non-dict values, invalid numeric confidence, conflicting fields, extra keys, invalid time, invalid payment deadline, PDF provider payload, corrupt/unreadable files, and manual correction round trips.
- Validate response schema before accepting `confidence`; currently arbitrary float values are clamped, and arbitrary values are stringified by `_clean`.
- Current benchmark suite should use clearly synthetic watermark-labeled fixtures: at least 20 unique tickets with varied authorities, languages, lighting, rotation, blur, missing data and PDF. Keep image ground truth in a separate reviewed manifest.
- Evaluation harness should report exact and normalized match by field, critical-field accuracy, missing rate, fabrication rate, invalid-output rate, latency, correction rate and actual cost only where provider usage metadata exists.

## Benchmark status

NOT_STARTED for dataset and measured evaluation. Mocked/unit behavior is not Bedrock accuracy evidence.
