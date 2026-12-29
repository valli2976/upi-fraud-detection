#!/usr/bin/env bash
set -euo pipefail
BASE_URL="${1:-http://localhost:8000}"
echo "Checking API health at ${BASE_URL}/health"
curl --fail --silent --show-error "${BASE_URL}/health" | python -m json.tool
