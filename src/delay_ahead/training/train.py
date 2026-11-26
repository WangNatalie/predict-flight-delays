"""Train the baselines and LightGBM; report validation metrics; save the run to models/<run_id>/ and reports/<run_id>/.

Usage: python -m delay_ahead.training.train [--sample]
The test set is not used here (see evaluation/evaluate.py).
"""

import argparse
import json
import shutil
from datetime import datetime

import joblib
import polars as pl

from delay_ahead.config import ROOT, data_path, load_config
from delay_ahead.data.split import stratified_sample
from delay_ahead.evaluation.metrics import best_f1_threshold, calibration_bins, summary, tier_table
from delay_ahead.models import gbdt
from delay_ahead.models.baseline import LogisticBaseline, RouteRateBaseline


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample", action="store_true", help="use the stratified development sample")
    args = parser.parse_args()

    cfg = load_config()
    processed = data_path(cfg, "processed_dir")
    df = pl.read_parquet(processed / "features.parquet").filter(pl.col("SPLIT") != "test")
    if args.sample:
        df = stratified_sample(df, cfg["data"]["sample_fraction"], cfg["model"]["seed"])
    enc = joblib.load(processed / "encoders.joblib")
    train, val = df.filter(pl.col("SPLIT") == "train"), df.filter(pl.col("SPLIT") == "val")
    y_val = val["IS_DELAYED"].to_numpy()
    print(f"train {train.height:,} rows, val {val.height:,} rows")

    route = RouteRateBaseline().fit(train)
    logistic = LogisticBaseline().fit(train).calibrate(val)

    booster = gbdt.fit(
        gbdt.to_model_input(train, enc["categories"]), train["IS_DELAYED"].to_numpy(),
        gbdt.to_model_input(val, enc["categories"]), y_val,
        cfg["model"], cfg["training"]["max_trees"], cfg["training"]["early_stopping_rounds"],
    )

    scores = {
        "route_rate_baseline": route.predict(val),
        "logistic_baseline": logistic.predict(val),
        "lightgbm": booster.predict(gbdt.to_model_input(val, enc["categories"]), num_iteration=booster.best_iteration),
    }
    bands = cfg["risk_bands"]
    report = {
        "rows": {"train": train.height, "val": val.height},
        "best_iteration": booster.best_iteration,
        "val": {name: summary(y_val, p, best_f1_threshold(y_val, p)) for name, p in scores.items()},
        "val_tiers": {name: tier_table(y_val, p, bands["medium"], bands["high"]) for name, p in scores.items()},
        "val_calibration_lightgbm": calibration_bins(y_val, scores["lightgbm"]),
        "feature_importance_gain": dict(sorted(
            zip(booster.feature_name(), booster.feature_importance("gain").round().tolist()),
            key=lambda kv: -kv[1])),
    }

    run_id = datetime.now().strftime("%Y%m%d-%H%M%S") + ("-sample" if args.sample else "")
    model_dir, report_dir = ROOT / "models" / run_id, ROOT / "reports" / run_id
    model_dir.mkdir(parents=True)
    report_dir.mkdir(parents=True)
    booster.save_model(model_dir / "model.txt", num_iteration=booster.best_iteration)
    shutil.copy(processed / "encoders.joblib", model_dir / "encoders.joblib")
    shutil.copy(ROOT / "configs" / "default.yaml", model_dir / "config.yaml")
    joblib.dump({"route_rate": route, "logistic": logistic}, model_dir / "baselines.joblib")
    (report_dir / "metrics.json").write_text(json.dumps(report, indent=2))

    print(json.dumps({"val": report["val"], "val_tiers": report["val_tiers"]}, indent=2))
    print(f"Saved run {run_id}")


if __name__ == "__main__":
    main()
