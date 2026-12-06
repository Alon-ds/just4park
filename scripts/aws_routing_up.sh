#!/bin/bash
# Start the public-lots service with AWS credentials for live routing.
# Usage: source scripts/aws_routing_up.sh
#
# Resolves credentials from the active AWS profile and passes them
# as env vars to the Docker container, since the container does not
# have the aws-login plugin.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

if ! command -v python3 &>/dev/null; then
  echo "python3 required" >&2
  exit 1
fi

echo "Resolving AWS credentials from host profile..."
eval "$(cd "$PROJECT_DIR" && source .venv/bin/activate && python3 -c "
import boto3, sys
try:
    s = boto3.Session()
    c = s.get_credentials().get_frozen_credentials()
    print(f'export AWS_ACCESS_KEY_ID=\"{c.access_key}\"')
    print(f'export AWS_SECRET_ACCESS_KEY=\"{c.secret_key}\"')
    if c.token:
        print(f'export AWS_SESSION_TOKEN=\"{c.token}\"')
except Exception as e:
    print(f'echo \"Failed to resolve credentials: {e}\" >&2; exit 1', file=sys.stdout)
")"

echo "Restarting public-lots-service with routing enabled..."
cd "$PROJECT_DIR"
docker compose up -d public-lots-service
echo "Done. Test: curl -s http://localhost:8002/v1/navigation/readiness | python3 -m json.tool"
