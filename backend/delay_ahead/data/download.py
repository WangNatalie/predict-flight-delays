"""Download the Kaggle 2015 flight delays dataset into data/raw/ and convert the CSV files to Parquet with Polars."""

import shutil
from pathlib import Path

import polars as pl

from delay_ahead.config import data_path, load_config

CSV_FILES = ["flights.csv", "airlines.csv", "airports.csv"]


def main() -> None:
    cfg = load_config()
    raw = data_path(cfg, "raw_dir")
    interim = data_path(cfg, "interim_dir")

    if not all((raw / f).exists() for f in CSV_FILES):
        import kagglehub

        src = Path(kagglehub.dataset_download("usdot/flight-delays"))
        for f in CSV_FILES:
            shutil.copy(src / f, raw / f)

    # October uses numeric airport IDs, so airport columns must be read as text
    flights = pl.read_csv(
        raw / "flights.csv",
        schema_overrides={"ORIGIN_AIRPORT": pl.Utf8, "DESTINATION_AIRPORT": pl.Utf8},
    )
    flights.write_parquet(interim / "flights_raw.parquet")
    print(f"Wrote {flights.height:,} flights to {interim / 'flights_raw.parquet'}")


if __name__ == "__main__":
    main()
