# Appeals runtime configuration

The final Compose override for Appeals is `compose.appeals-runtime.yml`. Keep it
last in `COMPOSE_FILE` so the effective provider and budget are explicit and do
not depend on the order of older evaluation overlays.

The file selects Sonnet 5 explicitly for extraction and for the prepared Legal
Agent drafting and revision paths. Drafting remains disabled and the budget is
zero by default. This is a deliberate paid-inference safety default. An
owner-approved window must provide an existing budget allowance before
recreating only `appeals-service`. No ledger reset is needed.

Check the non-paid readiness result with:

```text
curl http://127.0.0.1:8005/readiness
```

The endpoint does not call Bedrock, count tokens, reserve budget, or expose
credentials. It reports provider, model, local credential availability, budget
configuration, and the independent drafting setting.
