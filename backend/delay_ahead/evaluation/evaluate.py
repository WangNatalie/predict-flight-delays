"""Compare LightGBM against both baselines on the test set; write results to reports/final/.

Usage: python -m delay_ahead.evaluation.evaluate --run <run_id>
Run this one time only, after the model, features, and tier limits are final.
"""

import argparse
import json

import joblib
import lightgbm as lgb
import polars as pl
from sklearn.metrics import average_precision_score, roc_auc_score

from delay_ahead.config import ROOT, data_path, load_config
from delay_ahead.evaluation.metrics import calibration_bins, summary, tier_table
from delay_ahead.models import gbdt


def slices(test: pl.DataFrame, p, column: str) -> dict:
    df = test.select(column, "IS_DELAYED").with_columns(p=pl.Series(p))
    return {
        str(key[0]): {"n": g.height, "delay_rate": g["IS_DELAYED"].mean(),
                      "roc_auc": roc_auc_score(g["IS_DELAYED"], g["p"]),
                      "pr_auc": average_precision_score(g["IS_DELAYED"], g["p"])}
        for key, g in sorted(df.group_by(column))
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True, help="run id in models/")
    args = parser.parse_args()

    cfg = load_config()
    run = ROOT / "models" / args.run
    test = pl.read_parquet(data_path(cfg, "processed_dir") / "features.parquet").filter(pl.col("SPLIT") == "test")
    y = test["IS_DELAYED"].to_numpy()
    enc = joblib.load(run / "encoders.joblib")
    baselines = joblib.load(run / "baselines.joblib")
    raw = lgb.Booster(model_file=str(run / "model.txt")).predict(gbdt.to_model_input(test, enc["categories"]))
    scores = {
        "route_rate_baseline": baselines["route_rate"].predict(test),
        "logistic_baseline": baselines["logistic"].predict(test),
        "lightgbm": joblib.load(run / "calibrator.joblib").predict(raw),
    }
    # Classification thresholds come from validation, so the test set does not choose them
    val_report = json.loads((ROOT / "reports" / args.run / "metrics.json").read_text())["val"]
    bands = cfg["risk_bands"]
    report = {
        "run": args.run,
        "rows": test.height,
        "delay_rate": float(y.mean()),
        "test": {name: summary(y, p, val_report[name]["threshold"]) for name, p in scores.items()},
        "test_tiers": {name: tier_table(y, p, bands["medium"], bands["high"]) for name, p in scores.items()},
        "test_calibration_lightgbm": calibration_bins(y, scores["lightgbm"]),
        "slices_lightgbm": {c: slices(test, scores["lightgbm"], c) for c in ["MONTH", "AIRLINE"]},
    }

    out = ROOT / "reports" / "final"
    out.mkdir(parents=True, exist_ok=True)
    (out / "metrics.json").write_text(json.dumps(report, indent=2))
    print(json.dumps({k: report[k] for k in ["rows", "delay_rate", "test", "test_tiers", "test_calibration_lightgbm"]}, indent=2))


if __name__ == "__main__":
    main()
