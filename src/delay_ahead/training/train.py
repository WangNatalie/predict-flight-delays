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
from delay_ahead.evaluation.metrics import best_f1_threshold, calibration_bins, suggest_tiers, summary, tier_table
from delay_ahead.features.build import FEATURES, NUM_FEATURES
from delay_ahead.features.encoders import RATE_COLUMNS, add_rates, fit_encoders
from delay_ahead.models import calibration, gbdt
from delay_ahead.models.baseline import LogisticBaseline, RouteRateBaseline


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample", action="store_true", help="use the stratified development sample")
    parser.add_argument("--drop", default="", help="comma-separated numeric features to leave out (ablation)")
    parser.add_argument("--purge", action="store_true",
                        help="train without the train weeks next to val weeks (week mod 5 == 2), to stop date memorization")
    parser.add_argument("--seed", type=int, help="override the model seed (noise estimate)")
    args = parser.parse_args()
    drop = [f for f in args.drop.split(",") if f]
    # In-place, so that the lists that gbdt and baseline import also change
    for f in drop:
        FEATURES.remove(f)
        NUM_FEATURES.remove(f)

    cfg = load_config()
    if args.seed is not None:
        cfg["model"]["seed"] = args.seed
    processed = data_path(cfg, "processed_dir")
    df = pl.read_parquet(processed / "features.parquet").filter(pl.col("SPLIT") != "test")
    if args.sample:
        df = stratified_sample(df, cfg["data"]["sample_fraction"], cfg["model"]["seed"])
    enc = joblib.load(processed / "encoders.joblib")
    if args.purge:
        df = df.filter(~((pl.col("SPLIT") == "train") & (pl.col("WEEK") % 5 == 2))).drop(RATE_COLUMNS.values())
        enc = fit_encoders(df.filter(pl.col("SPLIT") == "train"))
        df = add_rates(df, enc)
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

    raw = booster.predict(gbdt.to_model_input(val, enc["categories"]), num_iteration=booster.best_iteration)
    calibrator = calibration.fit(raw, y_val)
    scores = {
        "route_rate_baseline": route.predict(val),
        "logistic_baseline": logistic.predict(val),
        "lightgbm_raw": raw,
        "lightgbm": calibrator.predict(raw),
    }
    bands = cfg["risk_bands"]
    report = {
        "rows": {"train": train.height, "val": val.height},
        "dropped_features": drop,
        "purged": args.purge,
        "seed": cfg["model"]["seed"],
        "best_iteration": booster.best_iteration,
        "val": {name: summary(y_val, p, best_f1_threshold(y_val, p)) for name, p in scores.items()},
        "val_tiers": {name: tier_table(y_val, p, bands["medium"], bands["high"]) for name, p in scores.items()},
        "val_calibration_lightgbm_raw": calibration_bins(y_val, raw),
        "val_calibration_lightgbm": calibration_bins(y_val, scores["lightgbm"]),
        "suggested_tiers": suggest_tiers(y_val, scores["lightgbm"]),
        "feature_importance_gain": dict(sorted(
            zip(booster.feature_name(), booster.feature_importance("gain").round().tolist()),
            key=lambda kv: -kv[1])),
    }

    run_id = datetime.now().strftime("%Y%m%d-%H%M%S") + ("-sample" if args.sample else "") + ("-purged" if args.purge else "")
    model_dir, report_dir = ROOT / "models" / run_id, ROOT / "reports" / run_id
    model_dir.mkdir(parents=True)
    report_dir.mkdir(parents=True)
    booster.save_model(model_dir / "model.txt", num_iteration=booster.best_iteration)
    joblib.dump(enc, model_dir / "encoders.joblib")
    shutil.copy(ROOT / "configs" / "default.yaml", model_dir / "config.yaml")
    joblib.dump(calibrator, model_dir / "calibrator.joblib")
    joblib.dump({"route_rate": route, "logistic": logistic}, model_dir / "baselines.joblib")
    (report_dir / "metrics.json").write_text(json.dumps(report, indent=2))

    print(json.dumps({k: report[k] for k in ["val", "val_tiers", "suggested_tiers", "val_calibration_lightgbm_raw"]}, indent=2))
    print(f"Saved run {run_id}")


if __name__ == "__main__":
    main()
