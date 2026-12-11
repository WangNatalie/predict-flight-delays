"""LightGBM binary classifier: build the input table, fit with early stopping, and predict."""

import lightgbm as lgb
import numpy as np
import pandas as pd
import polars as pl

from delay_ahead.features.build import CAT_FEATURES, FEATURES


def to_model_input(df: pl.DataFrame, categories: dict[str, list[str]]) -> pd.DataFrame:
    """Fixed category lists from train, so that codes match at prediction time. Unknown values become missing."""
    X = df.select(FEATURES).to_pandas()
    for col in CAT_FEATURES:
        X[col] = pd.Categorical(X[col], categories=categories[col])
    return X


def fit(X_train: pd.DataFrame, y_train: np.ndarray, X_val: pd.DataFrame, y_val: np.ndarray,
        params: dict, max_trees: int, early_stopping_rounds: int) -> lgb.Booster:
    params = {**params, "metric": ["average_precision", "auc"], "verbose": -1}
    train_set = lgb.Dataset(X_train, y_train, categorical_feature=CAT_FEATURES)
    val_set = lgb.Dataset(X_val, y_val, reference=train_set)
    return lgb.train(
        params, train_set, num_boost_round=max_trees, valid_sets=[val_set], valid_names=["val"],
        callbacks=[lgb.early_stopping(early_stopping_rounds, first_metric_only=True), lgb.log_evaluation(100)],
    )
