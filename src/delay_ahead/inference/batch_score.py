"""Score one airline's flights for the API; also save hourly airport counts for what-if scoring.

Default input: the 2015 test weeks. With --flights, every flight in that file (e.g. data/interim/bts_flights.parquet).
Usage: python -m delay_ahead.inference.batch_score [--airline AA] [--flights PATH]
"""

import argparse

import joblib
import polars as pl

from delay_ahead.config import ROOT, data_path, load_config
from delay_ahead.features.build import FEATURES, schedule_features
from delay_ahead.features.encoders import apply_rates
from delay_ahead.inference.predict import GROUPS, Model

FLIGHT_COLUMNS = ["DATE", "AIRLINE", "FLIGHT_NUMBER", "TAIL_NUMBER", "ORIGIN_AIRPORT", "DESTINATION_AIRPORT",
                  "SCHEDULED_DEPARTURE", "SCHEDULED_ARRIVAL"]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--airline", default="AA")
    parser.add_argument("--flights", help="clean flights parquet to score instead of the 2015 test weeks")
    args = parser.parse_args()

    cfg = load_config()
    processed = data_path(cfg, "processed_dir")
    # Counts and aircraft legs come from the full schedule, as in training
    df = schedule_features(pl.read_parquet(args.flights or data_path(cfg, "interim_dir") / "flights_split.parquet"))

    counts = pl.concat([
        df.group_by("DATE", pl.col("ORIGIN_AIRPORT").alias("AIRPORT"), pl.col("DEP_HOUR").alias("HOUR"))
        .agg(pl.len().alias("DEP"), pl.lit(0, pl.UInt32).alias("ARR")),
        df.group_by("DATE", pl.col("DESTINATION_AIRPORT").alias("AIRPORT"), pl.col("ARR_HOUR").alias("HOUR"))
        .agg(pl.lit(0, pl.UInt32).alias("DEP"), pl.len().alias("ARR")),
    ]).group_by("DATE", "AIRPORT", "HOUR").agg(pl.col("DEP").sum(), pl.col("ARR").sum())

    # Rates for held-out rows come from all train rows (same encoders as the final model)
    enc = joblib.load(ROOT / "models" / "final" / "encoders.joblib")
    held_out = pl.col("SPLIT") == "test" if "SPLIT" in df.columns else pl.lit(True)
    flights = df.filter(held_out & (pl.col("AIRLINE") == args.airline)).sort("DATE", "DEP_MIN")
    flights = apply_rates(flights, enc["rates"], enc["prior"])
    airports = set(flights["ORIGIN_AIRPORT"]) | set(flights["DESTINATION_AIRPORT"])
    counts = counts.filter(pl.col("AIRPORT").is_in(airports))

    p, base, contrib = Model().score(flights)
    flights = flights.select(FLIGHT_COLUMNS + [c for c in FEATURES if c not in FLIGHT_COLUMNS] + ["IS_DELAYED"]) \
        .with_columns(
            (pl.col("AIRLINE") + pl.col("FLIGHT_NUMBER").cast(pl.Utf8) + "-" + pl.col("ORIGIN_AIRPORT") + "-"
             + pl.col("DATE").dt.strftime("%Y%m%d")).alias("ID"),
            pl.Series("PROBABILITY", p), pl.lit(base).alias("BASE"),
            *[pl.Series(f"C_{g}", contrib[g]) for g in GROUPS],
        ).unique("ID", keep="first", maintain_order=True)

    flights.write_parquet(processed / "scored_flights.parquet")
    counts.write_parquet(processed / "hourly_counts.parquet")
    print(f"Scored {flights.height:,} {args.airline} flights on {flights['DATE'].n_unique()} dates; base {base:.3f}; "
          f"mean probability {flights['PROBABILITY'].mean():.3f}")


if __name__ == "__main__":
    main()
