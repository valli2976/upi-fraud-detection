"""Compare three models, pick one on validation data, evaluate once on test data."""
import json
from pathlib import Path

import joblib
import numpy as np
import sklearn
import xgboost
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (average_precision_score, confusion_matrix,
                             precision_recall_fscore_support)

from fraud.data import generate
from fraud.features import to_matrix

OUT = Path(__file__).resolve().parent.parent / "model"


def best_threshold(y, p) -> float:
    def f1(t):
        return precision_recall_fscore_support(
            y, p >= t, average="binary", zero_division=0)[2]
    return round(float(max(np.linspace(0.02, 0.98, 97), key=f1)), 2)


def evaluate(y, p, threshold) -> dict:
    precision, recall, f1, _ = precision_recall_fscore_support(
        y, p >= threshold, average="binary", zero_division=0)
    tn, fp, fn, tp = confusion_matrix(y, p >= threshold, labels=[0, 1]).ravel()
    return {"threshold": threshold, "precision": round(float(precision), 3),
            "recall": round(float(recall), 3), "f1": round(float(f1), 3),
            "pr_auc": round(float(average_precision_score(y, p)), 3),
            "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)}}


def train_network(x, y, x_val, y_val, weight):
    import tensorflow as tf

    tf.keras.utils.set_random_seed(7)
    norm = tf.keras.layers.Normalization()
    norm.adapt(x)
    net = tf.keras.Sequential([
        tf.keras.Input(shape=(x.shape[1],)), norm,
        tf.keras.layers.Dense(32, activation="relu"),
        tf.keras.layers.Dense(16, activation="relu"),
        tf.keras.layers.Dense(1, activation="sigmoid"),
    ])
    net.compile(optimizer="adam", loss="binary_crossentropy",
                metrics=[tf.keras.metrics.AUC(curve="PR", name="pr_auc")])
    stop = tf.keras.callbacks.EarlyStopping(
        monitor="val_pr_auc", mode="max", patience=4, restore_best_weights=True)
    net.fit(x, y, validation_data=(x_val, y_val), epochs=30, batch_size=256,
            class_weight={0: 1.0, 1: weight}, callbacks=[stop], verbose=0)
    return net


def main(n: int = 100_000) -> dict:
    rows = generate(n)
    x = to_matrix(rows)
    y = np.array([r["is_fraud"] for r in rows])
    a, b = int(n * 0.7), int(n * 0.85)  # train / validation / test
    ratio = float((y[:a] == 0).sum() / y[:a].sum())
    weight = float(np.sqrt(ratio))  # softened class weight for imbalance

    forest = RandomForestClassifier(
        n_estimators=150, max_depth=10, min_samples_leaf=5,
        class_weight={0: 1.0, 1: weight}, random_state=7, n_jobs=-1).fit(x[:a], y[:a])
    forest.n_jobs = 1  # faster for single-row serving
    boost = xgboost.XGBClassifier(
        n_estimators=200, max_depth=4, learning_rate=0.05, subsample=0.9,
        scale_pos_weight=weight, random_state=7, eval_metric="aucpr").fit(x[:a], y[:a])
    net = train_network(x[:a], y[:a], x[a:b], y[a:b], weight)

    models = {"random_forest": forest, "xgboost": boost, "neural_network": net}

    def predict(name, data):
        if name == "neural_network":
            return net.predict(data, verbose=0).ravel()
        return models[name].predict_proba(data)[:, 1]

    results, val_scores = {}, {}
    for name in models:
        val = predict(name, x[a:b])
        val_scores[name] = float(average_precision_score(y[a:b], val))
        results[name] = evaluate(y[b:], predict(name, x[b:]), best_threshold(y[a:b], val))
    best = max(val_scores, key=val_scores.get)
    threshold = results[best]["threshold"]

    OUT.mkdir(exist_ok=True)
    for old in OUT.glob("model.*"):
        old.unlink()
    if best == "neural_network":
        net.save(OUT / "model.keras")
    else:
        joblib.dump(models[best], OUT / "model.joblib", compress=3)
    rng = np.random.default_rng(7)
    np.save(OUT / "background.npy", x[rng.choice(a, 50, replace=False)])

    ratios = np.array([r["amount"] / r["user_avg_amount"] for r in rows[:a]])
    edges = [0.5, 1.0, 2.0, 5.0]
    baseline = np.bincount(np.digitize(ratios, edges), minlength=5) / len(ratios)
    report = {
        "model": best, "threshold": threshold,
        "medium_threshold": round(threshold * 0.3, 3),
        "validation_pr_auc": {k: round(v, 3) for k, v in val_scores.items()},
        "test": results, "test_rows": n - b, "test_fraud": int(y[b:].sum()),
        "drift_baseline": {"edges": edges, "share": baseline.round(5).tolist()},
        "versions": {"scikit-learn": sklearn.__version__, "xgboost": xgboost.__version__},
    }
    (OUT / "report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    main()
