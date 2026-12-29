#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ ! -f .env ]]; then echo '.env not found; refusing to continue.' >&2; exit 1; fi
set -a; source .env; set +a
: "${POSTGRES_PASSWORD:?POSTGRES_PASSWORD is missing}"
mkdir -p backups
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
file="backups/fraud-${stamp}.sql.gz"
docker compose exec -T db sh -c 'PGPASSWORD="$POSTGRES_PASSWORD" pg_dump -U fraud -d fraud' | gzip > "$file"
echo "Database backup written to $file"
