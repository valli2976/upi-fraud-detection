# Design note

**Problem.** Flag suspicious UPI transfers quickly, with a reason an analyst can read.

**Choices and trade-offs**
- Three models are compared; the winner is saved, so builds do not retrain.
- SHAP runs only for Medium and High risk, to keep common requests fast.
- SHAP describes how the model behaved. It does not prove why a payment is fraud.
- Pub/Sub can redeliver: a unique `txn_id` prevents duplicate rows. Alerts can
  repeat, so alert consumers should ignore a `txn_id` they have seen.
- Invalid messages are dropped with a warning; a dead-letter topic would keep them.
- Tables are created at startup. Add Alembic migrations before changing the schema.
