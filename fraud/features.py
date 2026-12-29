"""One feature function shared by training and serving (avoids train/serve skew)."""
import math

import numpy as np

FEATURES = [
    "log_amount", "amount_ratio", "hour_sin", "hour_cos",
    "new_device", "new_payee", "txns_last_hour",
]


def to_vector(t: dict) -> list[float]:
    ratio = t["amount"] / max(t["user_avg_amount"], 1.0)
    angle = 2 * math.pi * t["hour"] / 24
    return [
        math.log1p(t["amount"]), math.log1p(ratio),
        math.sin(angle), math.cos(angle),
        float(t["new_device"]), float(t["new_payee"]),
        float(t["txns_last_hour"]),
    ]


def to_matrix(rows: list[dict]) -> np.ndarray:
    return np.array([to_vector(r) for r in rows], dtype="float32")
