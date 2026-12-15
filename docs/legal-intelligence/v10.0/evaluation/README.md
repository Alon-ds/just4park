# V9 evaluation fixtures, V10 integrity packaging

This package reuses the existing 100 V9 synthetic scenario records; it does not invent another evaluation dataset. The original combined file remains preserved at `../v9/synthetic-evaluation.jsonl`. V10 creates byte-for-byte JSONL record copies split into `development.jsonl` (80) and `heldout/heldout.jsonl` (20) so prompt work can avoid opening held-out expected behaviors. These are summary fixtures only, not reference answers or model results.

Do not inspect held-out records while changing the prompt. The integrity script verifies IDs and record hashes/counts, but does not itself guarantee organizational access control or prevent a developer from opening the file. An independent evaluator must run and score the held-out set after the prompt is frozen. No model was run for V10.
