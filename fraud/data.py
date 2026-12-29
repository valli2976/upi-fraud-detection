"""Synthetic UPI transactions. No real bank or user data is used."""
import numpy as np

HIGH_AMOUNT_RATIO = 5.0


def generate(n: int = 100_000, seed: int = 42) -> list[dict]:
    """Return n transactions; a small share follow (noisy) fraud patterns."""
    rng = np.random.default_rng(seed)
    user_avg = rng.lognormal(mean=6.2, sigma=0.6, size=2000)
    rows = []
    for i in range(n):
        user = int(rng.integers(len(user_avg)))
        fraud = rng.random() < 0.015
        if fraud:
            ratio = rng.lognormal(1.8, 0.9)
            hour = int(rng.integers(0, 6) if rng.random() < 0.5 else rng.integers(0, 24))
            new_device = rng.random() < 0.6
            new_payee = rng.random() < 0.8
            recent = int(rng.poisson(3))
        else:
            ratio = rng.lognormal(-0.1, 0.7)
            hour = int(rng.normal(14, 4.5)) % 24
            new_device = rng.random() < 0.03
            new_payee = rng.random() < 0.15
            recent = int(rng.poisson(0.6))
        rows.append({
            "txn_id": f"T{seed}-{i:07d}",
            "user_id": f"U{user:05d}",
            "amount": round(float(user_avg[user] * ratio), 2),
            "user_avg_amount": round(float(user_avg[user]), 2),
            "hour": hour,
            "new_device": int(new_device),
            "new_payee": int(new_payee),
            "txns_last_hour": recent,
            "is_fraud": int(fraud),
        })
    return rows
