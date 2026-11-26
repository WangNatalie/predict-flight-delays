"""Fit category lists and out-of-fold target-encoded delay rates on the train set only."""

import polars as pl

# Pseudo-count: a category with few flights is pulled toward the overall delay rate
SMOOTHING = 50

RATE_COLUMNS = {
    "ROUTE": "ROUTE_DELAY_RATE",
    "ORIGIN_AIRPORT": "ORIGIN_DELAY_RATE",
    "DESTINATION_AIRPORT": "DEST_DELAY_RATE",
    "AIRLINE": "AIRLINE_DELAY_RATE",
}
CATEGORY_COLUMNS = ["AIRLINE", "ORIGIN_AIRPORT", "DESTINATION_AIRPORT", "ROUTE"]


def _rates(rows: pl.DataFrame, col: str, prior: float) -> dict[str, float]:
    t = rows.group_by(col).agg(pl.col("IS_DELAYED").sum().alias("s"), pl.len().alias("c"))
    return dict(zip(t[col], (t["s"] + SMOOTHING * prior) / (t["c"] + SMOOTHING)))


def fit_encoders(train: pl.DataFrame) -> dict:
    prior = float(train["IS_DELAYED"].mean())
    return {
        "prior": prior,
        "rates": {col: _rates(train, col, prior) for col in RATE_COLUMNS},
        "categories": {col: sorted(train[col].unique().to_list()) for col in CATEGORY_COLUMNS},
    }


def apply_rates(df: pl.DataFrame, rates: dict[str, dict[str, float]], prior: float) -> pl.DataFrame:
    return df.with_columns(
        pl.col(col).replace_strict(rates[col], default=prior, return_dtype=pl.Float64).alias(name)
        for col, name in RATE_COLUMNS.items()
    )


def add_rates(df: pl.DataFrame, enc: dict) -> pl.DataFrame:
    """Train rows get rates from the other train week-folds; val/test rows get rates from all train rows."""
    train = df.filter(pl.col("SPLIT") == "train").with_columns((pl.col("WEEK") % 5).alias("_fold"))
    parts = []
    for fold in train["_fold"].unique().to_list():
        others = train.filter(pl.col("_fold") != fold)
        prior = float(others["IS_DELAYED"].mean())
        rates = {col: _rates(others, col, prior) for col in RATE_COLUMNS}
        parts.append(apply_rates(train.filter(pl.col("_fold") == fold), rates, prior))
    held_out = apply_rates(df.filter(pl.col("SPLIT") != "train"), enc["rates"], enc["prior"])
    return pl.concat([pl.concat(parts).drop("_fold"), held_out])
