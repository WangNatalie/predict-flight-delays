"""Split flights into train, validation, and test sets by week blocks; make a stratified development sample."""

import polars as pl

from delay_ahead.config import data_path, load_config


def week_number() -> pl.Expr:
    return ((pl.date(pl.col("YEAR"), pl.col("MONTH"), pl.col("DAY")).dt.ordinal_day() - 1) // 7).alias("WEEK")


def assign_split(df: pl.DataFrame, split_cfg: dict) -> pl.DataFrame:
    mod = pl.col("WEEK") % 5
    return df.with_columns(week_number()).with_columns(
        pl.when(mod.is_in(split_cfg["train_weeks_mod5"])).then(pl.lit("train"))
        .when(mod.is_in(split_cfg["val_weeks_mod5"])).then(pl.lit("val"))
        .when(mod.is_in(split_cfg["test_weeks_mod5"])).then(pl.lit("test"))
        .alias("SPLIT")
    )


def stratified_sample(df: pl.DataFrame, fraction: float, seed: int = 42) -> pl.DataFrame:
    """Sample the same fraction from each (split, month, airline, label) group."""
    if fraction >= 1:
        return df
    groups = ["SPLIT", "MONTH", "AIRLINE", "IS_DELAYED"]
    return (
        df.with_columns(pl.int_range(pl.len()).shuffle(seed).over(groups).alias("_r"), pl.len().over(groups).alias("_n"))
        .filter(pl.col("_r") < (pl.col("_n") * fraction).ceil())
        .drop("_r", "_n")
    )


def main() -> None:
    cfg = load_config()
    interim = data_path(cfg, "interim_dir")
    df = assign_split(pl.read_parquet(interim / "flights_clean.parquet"), cfg["data"]["split"])
    df.write_parquet(interim / "flights_split.parquet")
    summary = (
        df.filter(pl.col("IS_DELAYED").is_not_null())
        .group_by("SPLIT").agg(pl.len().alias("flights"), pl.col("IS_DELAYED").mean().alias("delay_rate"),
                               pl.col("MONTH").n_unique().alias("months"))
        .sort("SPLIT")
    )
    print(summary)


if __name__ == "__main__":
    main()
