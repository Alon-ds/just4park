"""Run inside appeals-service: python -m scripts.appeals.check_appeals_bedrock."""

import sys


def main() -> int:
    """Check inside the appeals service that Bedrock can be reached: the credentials, then a call
    to the model. It prints the stage that failed and returns a non-zero code on a failure.
    """
    import boto3
    from botocore.config import Config

    from services.shared.config import settings

    stage = "credentials"
    try:
        session = boto3.Session()
        credentials = session.get_credentials()
        if credentials is None:
            print("FAIL credentials: no AWS credential provider")
            return 1
        credentials.get_frozen_credentials()
        print("PASS credentials: resolved")
        stage = "converse"
        client = session.client(
            "bedrock-runtime",
            region_name=settings.AWS_REGION,
            config=Config(connect_timeout=5, read_timeout=30, retries={"max_attempts": 0}),
        )
        result = client.converse(
            modelId=settings.BEDROCK_MODEL,
            messages=[{"role": "user", "content": [{"text": "Reply with OK."}]}],
            inferenceConfig={"maxTokens": 16},
        )
        if not result.get("output", {}).get("message", {}).get("content"):
            print("FAIL converse: empty output")
            return 1
        print("PASS converse: model responded")
        return 0
    except Exception as exc:
        # Never print exception payloads, credentials, or account identifiers.
        print(f"FAIL {stage}: {type(exc).__name__}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
