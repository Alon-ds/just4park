# Appeals Bedrock reliability audit

Updated: 2026-12-09. No AWS account API call, credential inspection, or paid inference was performed. AWS MCP `search_documentation` returned `Unknown tool: 'aws___search_documentation'`; the local `amazon-bedrock` skill and AWS SDK documentation were consulted instead.

## Source-level assessment

- Region defaults to `us-east-1`; model defaults to `us.anthropic.claude-sonnet-5-5`.
- Extraction provider defaults to `disabled`, consistent with opt-in billing.
- A Bedrock runtime client is created through a boto3 `Session` using the default provider chain and cached by the module-level extractor singleton.
- Expired-token codes `ExpiredToken`, `ExpiredTokenException`, and `RequestExpired` cause both Session and client reconstruction and one explicit retry. This does not prove recovery for every credential provider or STS expiration scenario.
- The SDK call runs in `asyncio.to_thread` with 5-second connect and 60-second read timeouts. Adaptive retry is configured for three total attempts. AWS SDK guidance describes adaptive mode as adding client-side throttling; its behavior is not a substitute for verifying service quotas or credential refresh.
- Access denied, throttling, unavailable-model errors, timeouts and generic failures fall back to manual entry with safe error codes; exception messages are not logged. Botocore read/connect timeout classes are handled as timeouts.
- Response parsing accepts the first text block and valid JSON object only. Malformed JSON or non-object JSON yields `{}`; per-field non-string values are marked invalid/unknown instead of stringified.
- Actual mocked coverage now includes expired credential retry, timeout configuration, AccessDenied, throttling, unavailable model, malformed/non-object JSON, timeout and generic manual fallback. Missing-credential smoke test remains in the diagnostic test suite; no live behavior is claimed.

## Model and IAM verification

Model availability, inference profile requirements, supported image/PDF modalities, permissions, account access, credential source, container identity, and restart persistence remain unverified because AWS tooling/account reads were not run. No credentials or secret values were printed.

AWS SDK docs describe Botocore `connect_timeout`/`read_timeout` and adaptive retries; the code uses these settings with a bounded total-attempt count. See [Botocore Config reference](https://docs.aws.amazon.com/botocore/latest/reference/config.html) and [Boto3 retry guide](https://docs.aws.amazon.com/boto3/latest/guide/retries.html). This does not verify the configured model identifier or account access.

## Safe future smoke test

Use an approved non-production AWS identity and a reviewed local environment with provider explicitly enabled. The repository diagnostic command is:

```sh
docker compose up -d --build appeals-service
docker compose exec appeals-service python -m scripts.check_appeals_bedrock
```

This performs a billable text inference per `docs/appeals-bedrock-runtime.md`; obtain owner authorization before running it. It is connectivity-only, not ticket extraction validation. Do not pass ticket documents to the smoke test.

## Recommended mocked coverage

Remaining mocked cases: repeated expired-token failure, empty text block, missing output/message/content, valid object with unexpected field schema, and a direct NoCredentialsError mapping assertion. Assert logs never contain credentials, ticket content, model response bodies, or exception messages with sensitive payloads.
