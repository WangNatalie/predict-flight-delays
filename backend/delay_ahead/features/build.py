"""Make model features from the published schedule (see training plan section 3)."""

import math

import joblib
import pandas as pd
import polars as pl
from pandas.tseries.holiday import USFederalHolidayCalendar

from delay_ahead.config import data_path, load_config
from delay_ahead.features.encoders import RATE_COLUMNS, add_rates, fit_encoders

CAT_FEATURES = ["AIRLINE", "ORIGIN_AIRPORT", "DESTINATION_AIRPORT", "ROUTE"]
NUM_FEATURES = [
    "MONTH", "DAY_OF_WEEK", "DEP_HOUR", "ARR_HOUR",
    "DEP_TIME_SIN", "DEP_TIME_COS", "MONTH_SIN", "MONTH_COS",
    "DAYS_TO_HOLIDAY", "DAYS_SINCE_HOLIDAY",
    "DISTANCE", "SCHEDULED_TIME",
    "LEG_NUMBER",
    "ORIGIN_DEP_HOUR_COUNT", "DEST_ARR_HOUR_COUNT",
    "ORIGIN_CONGESTION_RATIO", "DEST_CONGESTION_RATIO", "SCHEDULE_PADDING",
    *RATE_COLUMNS.values(),
]
FEATURES = CAT_FEATURES + NUM_FEATURES
ID_COLUMNS = ["DATE", "FLIGHT_NUMBER", "TAIL_NUMBER", "SCHEDULED_DEPARTURE", "SCHEDULED_ARRIVAL"]
HOLIDAY_CAP_DAYS = 7


def _hhmm_to_minutes(col: str) -> pl.Expr:
    return ((pl.col(col) // 100) * 60 + pl.col(col) % 100) % 1440


def holiday_table(dates: pl.Series) -> pl.DataFrame:
    days = pd.to_datetime(dates.to_pandas())
    # 120 days: the longest gap between federal holidays is Presidents' Day to Memorial Day (~100 days)
    hol = USFederalHolidayCalendar().holidays(days.min() - pd.Timedelta(days=120), days.max() + pd.Timedelta(days=120))
    to_next = [min((h - d).days for h in hol if h >= d) for d in days]
    since = [min((d - h).days for h in hol if h <= d) for d in days]
    return pl.DataFrame({"DATE": dates, "DAYS_TO_HOLIDAY": to_next, "DAYS_SINCE_HOLIDAY": since}).with_columns(
        pl.col("DAYS_TO_HOLIDAY", "DAYS_SINCE_HOLIDAY").clip(upper_bound=HOLIDAY_CAP_DAYS)
    )


def schedule_features(df: pl.DataFrame) -> pl.DataFrame:
    """Features from the schedule only. Run on all scheduled flights, also ones cancelled later."""
    df = df.with_columns(
        pl.date("YEAR", "MONTH", "DAY").alias("DATE"),
        _hhmm_to_minutes("SCHEDULED_DEPARTURE").alias("DEP_MIN"),
        _hhmm_to_minutes("SCHEDULED_ARRIVAL").alias("ARR_MIN"),
        (pl.col("ORIGIN_AIRPORT") + "-" + pl.col("DESTINATION_AIRPORT")).alias("ROUTE"),
    ).with_columns(
        (pl.col("DEP_MIN") // 60).alias("DEP_HOUR"),
        (pl.col("ARR_MIN") // 60).alias("ARR_HOUR"),
        (2 * math.pi * pl.col("DEP_MIN") / 1440).sin().alias("DEP_TIME_SIN"),
        (2 * math.pi * pl.col("DEP_MIN") / 1440).cos().alias("DEP_TIME_COS"),
        (2 * math.pi * (pl.col("MONTH") - 1) / 12).sin().alias("MONTH_SIN"),
        (2 * math.pi * (pl.col("MONTH") - 1) / 12).cos().alias("MONTH_COS"),
    ).with_columns(
        pl.len().over("DATE", "ORIGIN_AIRPORT", "DEP_HOUR").alias("ORIGIN_DEP_HOUR_COUNT"),
        pl.len().over("DATE", "DESTINATION_AIRPORT", "ARR_HOUR").alias("DEST_ARR_HOUR_COUNT"),
        # Minutes more (+) or less (-) than the usual scheduled time for the route
        (pl.col("SCHEDULED_TIME") - pl.col("SCHEDULED_TIME").median().over("ROUTE")).alias("SCHEDULE_PADDING"),
    ).with_columns(
        # Hourly count relative to the airport's usual busy hour (90th percentile), so that size and load are separate
        (pl.col("ORIGIN_DEP_HOUR_COUNT") / pl.col("ORIGIN_DEP_HOUR_COUNT").quantile(0.9).over("ORIGIN_AIRPORT"))
        .alias("ORIGIN_CONGESTION_RATIO"),
        (pl.col("DEST_ARR_HOUR_COUNT") / pl.col("DEST_ARR_HOUR_COUNT").quantile(0.9).over("DESTINATION_AIRPORT"))
        .alias("DEST_CONGESTION_RATIO"),
    )

    # Aircraft chain: order each aircraft's flights in a day by scheduled departure
    df = df.sort("TAIL_NUMBER", "DATE", "DEP_MIN", nulls_last=True)
    # TAIL_NUMBER is the aircraft that actually flew. Ground time between legs is not used: after aircraft
    # swaps on bad days the chain breaks, which leaks the outcome (65% delay rate vs 19%).
    df = df.with_columns(
        pl.when(pl.col("TAIL_NUMBER").is_not_null())
        .then(pl.int_range(1, pl.len() + 1).over("TAIL_NUMBER", "DATE")).alias("LEG_NUMBER"),
    )

    return df.join(holiday_table(df["DATE"].unique()), on="DATE", how="left")


def main() -> None:
    cfg = load_config()
    interim = data_path(cfg, "interim_dir")
    processed = data_path(cfg, "processed_dir")

    df = schedule_features(pl.read_parquet(interim / "flights_split.parquet"))
    df = df.filter(pl.col("IS_DELAYED").is_not_null()).drop("CANCELLED", "DIVERTED")

    enc = fit_encoders(df.filter(pl.col("SPLIT") == "train"))
    df = add_rates(df, enc)

    out = df.select(ID_COLUMNS + FEATURES + ["IS_DELAYED", "SPLIT", "WEEK"])
    out.write_parquet(processed / "features.parquet")
    joblib.dump(enc, processed / "encoders.joblib")
    print(f"Wrote {out.height:,} rows x {len(FEATURES)} features to {processed / 'features.parquet'}")
    print(out.select(NUM_FEATURES).null_count())


if __name__ == "__main__":
    main()
