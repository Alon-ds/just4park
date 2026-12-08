# Appeals Bedrock reliability audit

Date: 2026-12-08. No AWS API call, credential inspection, or paid inference was performed.

## Source-level assessment

- Region defaults to `us-east-1`; model defaults to `us.anthropic.claude-sonnet-5-5`.
- Extraction provider defaults to `disabled`, consistent with opt-in billing.
- A Bedrock runtime client is created once per extractor instance using boto3's default provider chain and cached by the module-level extractor singleton.
- Expired-token codes `ExpiredToken`, `ExpiredTokenException`, and `RequestExpired` cause client reconstruction and one retry. This does not prove refresh behavior for all credential providers or STS expiration scenarios.
- The SDK call runs in `asyncio.to_thread`; source shows no explicit SDK connect/read timeout or retry policy override.
- Throttling, access denied, and timeout become manual-entry failure states. No custom backoff is visible.
- Response parsing accepts first text block and `json.loads`; malformed JSON yields `{}`. JSON schema/field schema violations are normalized as missing/uncertain data, but exact unexpected response shape may raise and be caught by the outer fallback.
- Existing mocked smoke tests cover missing credentials, generic failure, empty response and success. They do not establish credential refresh or recovery, throttling, timeout, unavailable model, or detailed schema failure.

## Model and IAM verification

Model availability, inference profile requirements, supported image/PDF modalities, permissions, account access, credential source, container identity, and restart persistence remain unverified because AWS tooling/account reads were not run. No credentials or secret values were printed.

## Safe future smoke test

Use an approved non-production AWS identity and a reviewed local environment with provider explicitly enabled. The repository diagnostic command is:

```sh
docker compose up -d --build appeals-service
docker compose exec appeals-service python -m scripts.check_appeals_bedrock
```

This performs a billable text inference per `docs/appeals-bedrock-runtime.md`; obtain owner authorization before running it. It is connectivity-only, not ticket extraction validation. Do not pass ticket documents to the smoke test.

## Recommended mocked coverage

Add unit cases for no credentials, expired token followed by successful client recreation, repeated expiration, access denied, throttling with bounded retries, timeout, model unavailable, malformed JSON, empty text block, missing output/message/content, non-object JSON, and extra/missing fields. Assert logs never contain credentials, ticket content, model response bodies, or exception messages with sensitive payloads.
