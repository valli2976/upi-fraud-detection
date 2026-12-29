# Real-time UPI Fraud Detection

Scores payments for fraud, stores them in PostgreSQL, explains risky ones with
SHAP and shows them on a dashboard. **All data is synthetic.**

```mermaid
flowchart LR
  U[Browser] --> N[nginx dashboard] --> A[FastAPI] --> DB[(PostgreSQL)]
  P[Publisher] --> Q[Pub/Sub] --> S[Scorer worker] --> DB
  S --> T[fraud-alerts topic] --> L[Alert service]
  M[Saved model + SHAP] --> A
  M --> S
```

## Run with Docker

```bash
python scripts/make_env.py    # creates .env with random passwords
docker compose up --build
```

Dashboard: http://localhost:3000. API docs: http://localhost:8000/docs.
Sign in as `admin` or `analyst`; passwords are in `.env`.
If `python` is not found, try `python3`. Keep the same `.env` while the database
volume exists, or PostgreSQL will reject the new password.

Streaming (Pub/Sub emulator):

```bash
docker compose --profile streaming up -d --build
docker compose --profile streaming exec scorer python -m gcp.publisher --n 200
docker compose --profile streaming logs alerts
```

To send test traffic through the API instead (Python 3.13 on the host):

```bash
pip install -r requirements-dev.txt
# set ADMIN_PASSWORD in your shell to the value in .env
python -m scripts.simulate
```

## Test and retrain

```bash
python -m pytest -q        # SQLite; set TEST_DATABASE_URL for PostgreSQL
python -m fraud.train      # rewrites model/; commit the result
```

## Model comparison (test set: 15000 rows, 190 fraud)

| Model | Precision | Recall | F1 | PR-AUC | TP / FP / FN / TN |
|---|---|---|---|---|---|
| Random Forest | 0.932 | 0.863 | 0.896 | 0.948 | 164 / 12 / 26 / 14798 |
| Xgboost | 0.948 | 0.863 | 0.904 | 0.951 | 164 / 9 / 26 / 14801 |
| Neural Network | 0.933 | 0.874 | 0.902 | 0.954 | 166 / 12 / 24 / 14798 |

The model is chosen by validation PR-AUC (neural network), and each
threshold maximises F1 on validation data. The three are very close, so this does
not show that one is clearly better. Imbalance is handled with class weights.
These numbers reflect the data generator, **not** real payments.

Risk bands: High is at or above 0.9 (flagged and alerted); Medium is at
or above 0.27; the rest is Low.

## Roles

| Action | admin | analyst |
|---|---|---|
| View, search, label | yes | yes |
| Submit transactions, monitoring, audit log | yes | no |

## Monitoring

`/monitoring` (admin) reports scoring latency p50/p95, precision and recall on
analyst-labelled rows, and amount drift (PSI, from 200 transactions). Labelled
rows are not a random sample, so read those two figures with care.

## Limits

- Local demo only: no HTTPS, login rate limiting or token revocation
- Scorer and API share the database and code
- The caller supplies user history (average amount, recent count)
- `gcp/pipeline.py` (Dataflow to BigQuery) is optional and has not run on Google Cloud
- No cloud deployment yet
- Never send real UPI PINs, OTPs or payment credentials; unknown fields are rejected
