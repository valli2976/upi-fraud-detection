#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
command -v docker >/dev/null || { echo 'Docker is required.' >&2; exit 1; }
docker compose version >/dev/null
if [[ ! -f .env ]]; then
  python3 scripts/make_env.py
fi
docker compose up -d --build --wait
echo 'Application is ready at http://localhost:3000'
