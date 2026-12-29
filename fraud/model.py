"""Load the saved model, score transactions, explain them with SHAP."""
import json
from pathlib import Path

import joblib
import numpy as np
import shap

from fraud.features import FEATURES, to_matrix

DIR = Path(__file__).resolve().parent.parent / "model"


class FraudModel:
    def __init__(self, directory: Path = DIR):
        self.report = json.loads((directory / "report.json").read_text())
        self.background = np.load(directory / "background.npy")
        if self.report["model"] == "neural_network":
            import tensorflow as tf

            net = tf.keras.models.load_model(directory / "model.keras")
            self._predict = lambda x: net(x, training=False).numpy().ravel()
        else:
            # joblib uses pickle: only load model files that you trained yourself
            estimator = joblib.load(directory / "model.joblib")
            self._predict = lambda x: estimator.predict_proba(x)[:, 1]

    def score(self, txn: dict) -> float:
        return float(self._predict(to_matrix([txn]))[0])

    def risk(self, score: float) -> str:
        if score >= self.report["threshold"]:
            return "High"
        return "Medium" if score >= self.report["medium_threshold"] else "Low"

    def contributions(self, txn: dict) -> list[dict]:
        """Exact SHAP values: each feature's effect on the score, largest first."""
        explainer = shap.explainers.Exact(
            self._predict, shap.maskers.Independent(self.background, max_samples=50))
        values = explainer(to_matrix([txn])).values[0]
        pairs = sorted(zip(FEATURES, values), key=lambda p: -abs(p[1]))
        return [{"feature": f, "impact": round(float(v), 4)} for f, v in pairs]
