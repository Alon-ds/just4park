# Appeals Bedrock runtime check

Ticket extraction defaults to manual entry. Set `APPEALS_EXTRACTION_PROVIDER=bedrock`
in the selected Compose environment file only after approving billable inference.
Use `anthropic` to explicitly select the Anthropic adapter, or `disabled` for manual
entry. Run the Bedrock check from the repository root after configuring it.

```sh
docker compose up -d --build appeals-service
docker compose exec appeals-service python -m scripts.appeals.check_appeals_bedrock
```

This makes one small billable text inference call, without a ticket or personal data.
A pass proves runtime connectivity, not document extraction or frontend integration.

For local development, use a dedicated least-privilege AWS profile. If the container
has no credentials, export temporary credentials from the authenticated AWS CLI:

```sh
aws configure export-credentials --profile YOUR_PROFILE --format env
```

Do not paste the output into chat, logs, source files, or Git. Instead, use an
untracked local Compose override that forwards existing environment variables only
to appeals-service. Load the credentials into your local shell using the AWS CLI
and your approved credential workflow. A sample override follows:

```yaml
services:
  appeals-service:
    environment:
      - AWS_ACCESS_KEY_ID
      - AWS_SECRET_ACCESS_KEY
      - AWS_SESSION_TOKEN
```

Keep the override local and use both Compose files when recreating the service.
For EC2 production, prefer an appropriately scoped IAM role. Never commit secrets.

After the smoke check passes, upload the original ticket through the real web UI.
Verify the API response, persisted values and all eleven frontend fields. Record
only redacted evidence. Never submit a real appeal during testing.
