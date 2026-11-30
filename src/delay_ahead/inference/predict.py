"""Load the final model and score flights: calibrated delay probability plus SHAP contributions per reason group."""

import joblib
import lightgbm as lgb
import numpy as np
import polars as pl

from delay_ahead.config import ROOT
from delay_ahead.models import gbdt

# Model features grouped into the reason keys of inference/explain.py
GROUPS = {
    "DEP_HOUR": ["DEP_HOUR", "ARR_HOUR", "DEP_TIME_SIN", "DEP_TIME_COS"],
    "ORIGIN_VOLUME": ["ORIGIN_DEP_HOUR_COUNT", "ORIGIN_CONGESTION_RATIO"],
    "DEST_VOLUME": ["DEST_ARR_HOUR_COUNT", "DEST_CONGESTION_RATIO"],
    "LEG_OF_DAY": ["LEG_NUMBER"],
    "ROUTE_RATE": ["ROUTE", "ROUTE_DELAY_RATE", "ORIGIN_AIRPORT", "DESTINATION_AIRPORT", "ORIGIN_DELAY_RATE", "DEST_DELAY_RATE"],
    "AIRLINE": ["AIRLINE", "AIRLINE_DELAY_RATE"],
    "DISTANCE": ["DISTANCE", "SCHEDULED_TIME", "SCHEDULE_PADDING"],
    "MONTH": ["MONTH", "MONTH_SIN", "MONTH_COS", "DAYS_TO_HOLIDAY", "DAYS_SINCE_HOLIDAY"],
    "DAY_OF_WEEK": ["DAY_OF_WEEK"],
}


def _sigmoid(x: np.ndarray) -> np.ndarray:
    return 1 / (1 + np.exp(-x))


class Model:
    def __init__(self, path=ROOT / "models" / "final"):
        self.booster = lgb.Booster(model_file=str(path / "model.txt"))
        self.calibrator = joblib.load(path / "calibrator.joblib")
        self.categories = joblib.load(path / "encoders.joblib")["categories"]
        names = self.booster.feature_name()
        assert sorted(c for cols in GROUPS.values() for c in cols) == sorted(names)
        self._index = {g: [names.index(c) for c in cols] for g, cols in GROUPS.items()}

    def score(self, df: pl.DataFrame) -> tuple[np.ndarray, float, dict[str, np.ndarray]]:
        """Returns (probability, base value, contributions per group in probability points).

        SHAP values are in log-odds. Each group's share of the log-odds total is applied to
        (probability - base), so base + contributions = probability after calibration. Where calibration
        is flat (probability = base), the uncalibrated change is split instead, so the reasons keep their order.
        """
        contrib = self.booster.predict(gbdt.to_model_input(df, self.categories), pred_contrib=True)
        raw, raw_base = _sigmoid(contrib.sum(axis=1)), _sigmoid(contrib[:1, -1])
        p = self.calibrator.predict(raw)
        base = float(self.calibrator.predict(raw_base)[0])
        total = contrib[:, :-1].sum(axis=1)
        delta = np.where(np.abs(p - base) > 1e-9, p - base, raw - raw_base)
        scale = np.divide(delta, total, out=np.zeros_like(total), where=np.abs(total) > 1e-9)
        return p, base, {g: contrib[:, idx].sum(axis=1) * scale for g, idx in self._index.items()}
