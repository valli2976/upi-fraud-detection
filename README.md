# Real-time UPI Fraud Detection & Monitoring

A local demonstration system that scores **synthetic** UPI-like transactions, stores results in PostgreSQL, explains non-low-risk predictions, and displays monitoring, alert history and administrator audit activity.

> Safety and data note: this is an academic/demo system. Do not connect it to real payment credentials or use its model to make production financial decisions. Never submit UPI PINs, OTPs, passwords or card credentials. The API rejects unknown transaction fields.

## Architecture

```mermaid
flowchart LR
  B[Browser] --> N[nginx dashboard]
  N --> A[FastAPI]
  A --> D[(PostgreSQL)]
  P[Publisher] --> Q[Pub/Sub emulator]
  Q --> W[Scoring worker]
  W --> D
  W --> R[fraud-alerts topic]
  R --> L[Alert persistence worker]
  L --> D
  M[Saved model + SHAP] --> A
  M --> W
```

## Prerequisites

- Windows 10/11 with WSL2 and Ubuntu, or native Linux
- Docker Desktop with the WSL2 engine enabled (Windows), or Docker Engine + Compose plugin (Linux)
- Python 3.11+ for helper scripts/tests; Python 3.13 is used in CI
- Git

## Run locally with Docker

From the repository root (the directory containing `docker-compose.yml`):

```bash
python3 scripts/make_env.py   # Windows PowerShell: py scripts/make_env.py
# Creates .env once; do not commit or share this file.
docker compose up -d --build --wait
```

Open:

- Dashboard: http://localhost:3000
- API health: http://localhost:8000/health
- Interactive API docs: http://localhost:8000/docs

Sign in with username `admin` and the `ADMIN_PASSWORD` value in `.env`. The analyst account uses username `analyst` and `ANALYST_PASSWORD`. The app signs out on page reload; the JWT is held in browser memory only.

If port 8000 is already occupied, identify and stop the conflicting local process, or change only the host side of the mapping in `docker-compose.yml` from `127.0.0.1:8000:8000` to `127.0.0.1:8001:8000`. Then use `http://localhost:8001` for the API. Keep nginx's internal upstream `backend:8000` unchanged because Docker services communicate on the container port.

## Streaming demo and alert history

Start the optional Pub/Sub emulator and workers:

```bash
docker compose --profile streaming up -d --build --wait
```

Publish 200 synthetic transactions:

```bash
docker compose --profile streaming exec scorer python -m gcp.publisher --n 200
```

Check the alert worker:

```bash
docker compose --profile streaming logs -f alerts
```

High-risk predictions are stored once per transaction in the `alerts` table, both when scored directly through the API and when processed by the streaming worker. The alert worker safely deduplicates the Pub/Sub notification against an alert already written by the scoring service. Sign in as `admin` to view **Alert history** and change an alert to `OPEN`, `REVIEWED` or `FALSE_POSITIVE`. The audit log records these status changes. If the alert service is not running, high-risk messages may remain in Pub/Sub until it starts.

## Linux / Ubuntu operations

For Windows, open the Ubuntu app (WSL) and navigate to the project folder mounted under `/mnt/c/...`. Run these commands from the repository root:

```bash
chmod +x scripts/*.sh
./scripts/deploy.sh
./scripts/healthcheck.sh
```

The deployment script creates `.env` if absent and starts the Docker application. The health-check script calls the API health endpoint. To back up PostgreSQL:

```bash
./scripts/backup.sh
```

Backups are written to `backups/` with UTC timestamps. Protect backups because they contain transaction and audit records. Restore only into an intended database after stopping services and verifying the target; do not overwrite a valuable database blindly. Example restore procedure for a fresh local database:

```bash
gunzip -c backups/fraud-YYYYMMDDTHHMMSSZ.sql.gz | docker compose exec -T db psql -U fraud -d fraud
```

Useful operations:

```bash
docker compose ps
docker compose logs -f backend
docker compose logs -f frontend
docker compose restart backend
docker compose down             # stops containers; keeps named database volume
docker compose down -v          # DELETES the local database volume; use with care
```

Optional daily backup using cron (edit the path to your checkout):

```cron
0 2 * * * cd /path/to/upi-fraud-detection-main && ./scripts/backup.sh >> backups/cron.log 2>&1
```

## Features and roles

| Feature | Admin | Analyst |
|---|---:|---:|
| View/search transactions | Yes | Yes |
| Label transaction as fraud/genuine | Yes | Yes |
| Submit transactions through `/score` | Yes | No |
| Monitoring metrics | Yes | No |
| Alert history and alert status updates | Yes | No |
| Audit log | Yes | No |

Admin monitoring includes scoring latency p50/p95, precision/recall on analyst-reviewed transactions, and amount drift (PSI) when at least 200 recent records exist. Reviewed rows are not a random sample, so precision and recall can be biased.

## API quick reference

- `POST /auth/token` — obtain a one-hour bearer token
- `GET /health` — API/database/model health
- `POST /score` — score one transaction (admin)
- `GET /transactions` — search and paginate (admin/analyst)
- `PATCH /transactions/{txn_id}/label` — add analyst verdict
- `GET /stats` — risk counts
- `GET /monitoring` — operational/model metrics (admin)
- `GET /alerts` — recent persisted high-risk alerts (admin)
- `PATCH /alerts/{txn_id}/status?status=REVIEWED` — update alert status (admin)
- `GET /audit` — recent admin audit events (admin)

## Tests

```bash
python3 -m pip install -r requirements-dev.txt
python3 -m pytest -q
```

Tests use a temporary SQLite database by default. `TEST_DATABASE_URL` can point to a dedicated disposable PostgreSQL test database; the test fixture drops and recreates its tables, so never point it at production or personal data.

## Model comparison (test set: 15,000 rows, 190 fraud)

| Model | Precision | Recall | F1 | PR-AUC | TP / FP / FN / TN |
|---|---:|---:|---:|---:|---|
| Random Forest | 0.932 | 0.863 | 0.896 | 0.948 | 164 / 12 / 26 / 14798 |
| XGBoost | 0.948 | 0.863 | 0.904 | 0.951 | 164 / 9 / 26 / 14801 |
| Neural Network | 0.933 | 0.874 | 0.902 | 0.954 | 166 / 12 / 24 / 14798 |

The selected model is chosen by validation PR-AUC. These figures describe the synthetic data generator and are not evidence of real-world payment-fraud performance. Risk bands: High >= 0.9, Medium >= 0.27, otherwise Low.

## Limitations and security notes

- Local demo only: no HTTPS, token revocation or centralized rate limiter. Login throttling is in-memory per API process and resets on restart; deploy behind a properly configured gateway and shared rate limiter before multi-instance use.
- Default JWT lifetime is one hour. Passwords are hashed with scrypt; secrets are generated into `.env` and must not be committed.
- The caller supplies user-history features such as average amount and recent transaction count; the application does not independently verify them.
- The Pub/Sub emulator is for local development, not a production message broker.
- `gcp/pipeline.py` is optional and has not been validated on Google Cloud.
- No production cloud deployment, real bank integration, regulatory review or security audit is included.
