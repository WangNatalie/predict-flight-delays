"""Baselines: route historical delay rate, and logistic regression with class weights (Platt-calibrated)."""

import numpy as np
import polars as pl
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from delay_ahead.features.build import NUM_FEATURES

MIN_ROUTE_FLIGHTS = 50


class RouteRateBaseline:
    """Predict each route's train delay rate; routes with few flights use the origin airport's rate."""

    def fit(self, train: pl.DataFrame) -> "RouteRateBaseline":
        self.prior = float(train["IS_DELAYED"].mean())
        routes = train.group_by("ROUTE").agg(pl.col("IS_DELAYED").mean().alias("r"), pl.len().alias("n"))
        routes = routes.filter(pl.col("n") >= MIN_ROUTE_FLIGHTS)
        self.route_rate = dict(zip(routes["ROUTE"], routes["r"]))
        origins = train.group_by("ORIGIN_AIRPORT").agg(pl.col("IS_DELAYED").mean().alias("r"))
        self.origin_rate = dict(zip(origins["ORIGIN_AIRPORT"], origins["r"]))
        return self

    def predict(self, df: pl.DataFrame) -> np.ndarray:
        return df.select(
            pl.col("ROUTE").replace_strict(self.route_rate, default=None, return_dtype=pl.Float64)
            .fill_null(pl.col("ORIGIN_AIRPORT").replace_strict(self.origin_rate, default=self.prior,
                                                               return_dtype=pl.Float64))
        ).to_series().to_numpy()


class LogisticBaseline:
    """Logistic regression with balanced class weights on the numeric features, then Platt scaling."""

    def fit(self, train: pl.DataFrame) -> "LogisticBaseline":
        self.model = make_pipeline(
            SimpleImputer(strategy="median", add_indicator=True),
            StandardScaler(),
            LogisticRegression(class_weight="balanced", max_iter=1000),
        )
        self.model.fit(train.select(NUM_FEATURES).to_numpy(), train["IS_DELAYED"].to_numpy())
        self.platt = None
        return self

    def _score(self, df: pl.DataFrame) -> np.ndarray:
        return self.model.decision_function(df.select(NUM_FEATURES).to_numpy()).reshape(-1, 1)

    def calibrate(self, val: pl.DataFrame) -> "LogisticBaseline":
        self.platt = LogisticRegression().fit(self._score(val), val["IS_DELAYED"].to_numpy())
        return self

    def predict(self, df: pl.DataFrame) -> np.ndarray:
        return self.platt.predict_proba(self._score(df))[:, 1]
