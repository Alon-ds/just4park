# Historical S3 Aggregate Reader Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Serve bounded, checksum-verified categorical historical availability evidence without changing V1.1.

**Architecture:** Build an immutable aggregate from approved observation rows, store only the compact artifact in the approved research prefix, and load it once through a read-only in-memory S3 reader. Search V2 asks the reader for lot/time evidence only after model and current-persistence paths abstain.

**Tech Stack:** Python, boto3, gzip/CSV or Parquet, dataclasses, pytest, FastAPI response schemas.

## Global Constraints

- No V1.1/model/gate/threshold changes.
- No full historical download per search and no permanent local history.
- S3 writes only to approved research prefixes; RDS and production remain untouched.
- UNKNOWN and CLOSED are not availability evidence.

## Tasks

### Task 1: Aggregate contract and builder

Create `services/public_lots_service/services/historical_aggregate.py` and tests for deduplication, causal timestamps, day-balanced counts, and checksum manifest validation.

### Task 2: Read-only S3 reader

Create `services/public_lots_service/services/historical_s3_reader.py` with bounded object reads, manifest/version/checksum verification, atomic cache replacement, timeout/error diagnostics, and no local persistence.

### Task 3: Smart Fallback integration

Extend `smart_fallback.choose_fallback` with an aggregate evidence input and connect Search V2 for horizons over 30 minutes while preserving current persistence and model fields.

### Task 4: Acceptance

Run focused backend tests, frontend build/E2E, authenticated live searches, and approved isolated DB tests; report S3 permission or runtime blockers explicitly.
