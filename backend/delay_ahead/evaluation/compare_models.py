"""Compare other model types with LightGBM on the test weeks: Naive Bayes, random forest, linear SVM, neural network.

Each model uses the numeric features (as the logistic baseline does), trains on the train weeks (a sample for the
slower models), and is calibrated on validation with isotonic regression, so the risk tiers mean the same thing.
No model decision uses these results. Writes reports/final/model_comparison.json.

Usage: python -m delay_ahead.evaluation.compare_models
"""

import json
import time

import numpy as np
import polars as pl
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.naive_bayes import GaussianNB
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import LinearSVC

from delay_ahead.config import ROOT, data_path, load_config
from delay_ahead.evaluation.metrics import tier_table
from delay_ahead.features.build import NUM_FEATURES
from delay_ahead.inference.actions import risk_bands

SAMPLE = 500_000

MODELS = {
    "naive_bayes": (None, lambda: GaussianNB()),
    "random_forest": (SAMPLE, lambda: RandomForestClassifier(n_estimators=200, max_depth=16, min_samples_leaf=50, n_jobs=-1, random_state=0)),
    "linear_svm": (SAMPLE, lambda: LinearSVC(C=0.1, dual=False)),
    "neural_network": (SAMPLE, lambda: MLPClassifier(hidden_layer_sizes=(64, 32), early_stopping=True, max_iter=50, random_state=0)),
}


def _score(model, x: np.ndarray) -> np.ndarray:
    return model.predict_proba(x)[:, 1] if hasattr(model, "predict_proba") else model.decision_function(x)


def main() -> None:
    cfg = load_config()
    df = pl.read_parquet(data_path(cfg, "processed_dir") / "features.parquet", columns=NUM_FEATURES + ["SPLIT", "IS_DELAYED"])
    parts = {s: (df.filter(pl.col("SPLIT") == s).select(NUM_FEATURES).to_numpy(), df.filter(pl.col("SPLIT") == s)["IS_DELAYED"].to_numpy())
             for s in ("train", "val", "test")}
    (x_tr, y_tr), (x_val, y_val), (x_te, y_te) = parts["train"], parts["val"], parts["test"]
    medium, high = risk_bands().values()

    report = {"rows": {"train": len(y_tr), "val": len(y_val), "test": len(y_te)}, "sample": SAMPLE,
              "features": "numeric only (NUM_FEATURES)", "risk_bands": [medium, high], "models": {}}
    rng = np.random.default_rng(0)
    for name, (n, make) in MODELS.items():
        start = time.time()
        idx = rng.choice(len(y_tr), n, replace=False) if n else slice(None)
        model = make_pipeline(SimpleImputer(strategy="median", add_indicator=True), StandardScaler(), make())
        model.fit(x_tr[idx], y_tr[idx])
        iso = IsotonicRegression(out_of_bounds="clip").fit(_score(model, x_val), y_val)
        p = iso.predict(_score(model, x_te))
        tiers = tier_table(y_te, p, medium, high)
        report["models"][name] = {
            "train_rows": n or len(y_tr), "pr_auc": average_precision_score(y_te, p), "roc_auc": roc_auc_score(y_te, p),
            "high_share": tiers["High"]["share"], "high_precision": tiers["High"]["delay_rate"], "high_recall": tiers["High"]["recall"],
            "seconds": round(time.time() - start),
        }
        print(name, json.dumps(report["models"][name]), flush=True)

    (ROOT / "reports" / "final" / "model_comparison.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
