# Appeals V9 engineering checkpoint (12 December 2026)

## Runtime and safety

- Checkout: `devloper`, HEAD `02a81dc` at inspection. The pre-existing untracked swap file was not changed.
- Appeals health: HTTP 200, `db=up`; active connection reaches RDS with TLS enabled and a configured CA.
- The active Appeals container currently reports `APPEALS_DRAFTING_PROVIDER=bedrock` and `APPEALS_BEDROCK_DRAFTING_ENABLED=true`. Its image lacks the new budget module, CountTokens gate and prompt-version constant. It was not rebuilt or restarted in this task. Do not treat the source checkout as evidence of active safeguards.
- Local Bridge port 8765 was not listening. Live transfer was not attempted.

## CountTokens investigation

The AWS account and Appeals container both resolve to `arn:aws:iam::228281126655:user/alon`, through different credential providers (`login` on the host, `custom-process` in the container). The Sonnet 5.5 inference profile is `ACTIVE` with model ARNs in `us-east-1`, `us-east-2` and `us-west-2`.

| Probe | Observed result |
| --- | --- |
| `bedrock-runtime:CountTokens`, profile ID | `ValidationException: The provided model doesn't support counting tokens.` |
| `bedrock-runtime:CountTokens`, regional model ID | Same `ValidationException` |
| Mantle `count_tokens`, Sonnet 5.5, host and Appeals container | HTTP 404: model does not exist |
| Mantle `count_tokens`, Opus 5.5, same host identity | HTTP 200, 17 input tokens for synthetic text |
| Mantle `/v1/models`, `us-east-1` | 64 returned; Sonnet 5.5 absent |
| Mantle `/v1/models`, `us-east-2`, `us-west-2` | Sonnet 5.5 absent in returned lists |
| Mantle `/v1/organization/projects`, `us-east-1` | `default` project exists: `arn:aws:bedrock-mantle:us-east-1:228281126655:project/default` |

The `bedrock-runtime` failure is model incompatibility, not an IAM denial or malformed Converse body. Mantle access and token-count permission work for another model, while Sonnet 5.5 is not available through the tested Mantle catalog. Account entitlement or service-side availability for Sonnet 5.5 on Mantle remains unresolved. No IAM change is indicated by the observed errors; adding `bedrock:CountTokens` to the inference profile would not make the unsupported runtime endpoint work.

If a distinct evaluation role later lacks Mantle count permission, this is the narrowly scoped **proposed** policy for owner review. It was not applied and does not resolve the current 404:

```json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Sid": "CountSonnet55TokensInDefaultMantleProject",
    "Effect": "Allow",
    "Action": "bedrock-mantle:CountTokens",
    "Resource": "arn:aws:bedrock-mantle:us-east-1:228281126655:project/default",
    "Condition": {"StringEquals": {"bedrock-mantle:Model": "anthropic.claude-sonnet-5-5"}}
  }]
}
```

Official references: [AWS CountTokens](https://docs.aws.amazon.com/bedrock/latest/userguide/count-tokens.html), [Sonnet 5.5 model card](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-sonnet-5-5.html), [Mantle IAM actions](https://docs.aws.amazon.com/service-authorization/latest/reference/list_bedrock-mantle.html). Anthropic's [Bedrock price list](https://assets.claude.com/a04aca860a54b7323e33f449706e9b43680e1346.pdf) lists US Geo Standard at USD 2.20 per million input tokens and USD 11.00 per million output tokens. These prices match the guarded evaluation configuration.

## Implemented in the checkout

- A SQLite evaluation ledger outside the repository reserves worst-case USD before every paid request, serializes concurrent reservations and persists across process restarts. It never releases a reservation after an ambiguous failure. Actual usage is reconciled after response; missing usage fails closed.
- The service counts Sonnet 5.5 input tokens via a signed Mantle request. A 404, 403, malformed response or unavailable count stops Converse. Counted tokens receive a conservative reservation margin for mapping from Converse to Anthropic Messages.
- The Local Bridge exposes authenticated, origin-restricted progress polling. HTTP 202 remains launch acceptance only. The browser reports opening, authentication required, field discovery/filling where verified, review readiness, failure and closure without logging form values.
- The public official parking route returned HTTP 200 and opened the municipal identification page with two visible inputs. Post-identification field selectors remain unverified and live autofill remains gated. [Pre-auth screenshot](municipal-entry.png).

## Gates not passed

- No paid Converse call was made. Actual Sonnet output, latency, billed tokens and cost are unknown.
- The new ledger is not loaded in the active container. It needs a persistent path shared by all authorized evaluators before a controlled runtime cutover.
- The Legal Agent's source seeds remain discovery leads; no pending source was activated as law. Qualified legal review remains required.
- The four-stage website journey and post-auth municipal field mapping were not verified live. They require a synthetic authenticated Appeals session and owner-controlled municipal test authentication.
- No real appeal, RDS schema, IAM policy, credential, production deployment or municipal submission was changed.
