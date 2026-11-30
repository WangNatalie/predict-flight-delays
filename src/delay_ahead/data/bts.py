"""Convert BTS On-Time Reporting monthly zips (data/raw/bts/*.zip) to the clean flights schema for scoring.

Download a month: https://transtats.bts.gov/PREZIP/On_Time_Reporting_Carrier_On_Time_Performance_1987_present_<YYYY>_<M>.zip
Usage: python -m delay_ahead.data.bts
"""

import zipfile

import polars as pl

from delay_ahead.config import data_path, load_config
from delay_ahead.data.clean import KEEP_COLUMNS

RENAME = {
    "Year": "YEAR", "Month": "MONTH", "DayofMonth": "DAY", "DayOfWeek": "DAY_OF_WEEK",
    "Reporting_Airline": "AIRLINE", "Flight_Number_Reporting_Airline": "FLIGHT_NUMBER", "Tail_Number": "TAIL_NUMBER",
    "Origin": "ORIGIN_AIRPORT", "Dest": "DESTINATION_AIRPORT", "CRSDepTime": "SCHEDULED_DEPARTURE",
    "CRSArrTime": "SCHEDULED_ARRIVAL", "CRSElapsedTime": "SCHEDULED_TIME", "Distance": "DISTANCE",
    "Cancelled": "CANCELLED", "Diverted": "DIVERTED", "ArrDelay": "ARRIVAL_DELAY",
}


def read_month(path) -> pl.DataFrame:
    with zipfile.ZipFile(path) as z:
        name = next(n for n in z.namelist() if n.endswith(".csv"))
        df = pl.read_csv(z.read(name), columns=list(RENAME), infer_schema=False)
    return df.rename(RENAME).with_columns(
        pl.col("YEAR", "MONTH", "DAY", "DAY_OF_WEEK", "FLIGHT_NUMBER", "SCHEDULED_DEPARTURE", "SCHEDULED_ARRIVAL").cast(pl.Int64),
        pl.col("SCHEDULED_TIME", "DISTANCE", "CANCELLED", "DIVERTED", "ARRIVAL_DELAY").cast(pl.Float64),
    ).with_columns(pl.col("SCHEDULED_TIME", "DISTANCE", "CANCELLED", "DIVERTED").cast(pl.Int64))


def main() -> None:
    cfg = load_config()
    paths = sorted((data_path(cfg, "raw_dir") / "bts").glob("*.zip"))
    df = pl.concat([read_month(p) for p in paths])
    completed = (pl.col("CANCELLED") == 0) & (pl.col("DIVERTED") == 0)
    df = df.with_columns(
        pl.when(completed).then((pl.col("ARRIVAL_DELAY") >= 15).cast(pl.Int8)).alias("IS_DELAYED"),
        pl.when(pl.col("TAIL_NUMBER") != "").then(pl.col("TAIL_NUMBER")).alias("TAIL_NUMBER"),
    ).unique(["YEAR", "MONTH", "DAY", "AIRLINE", "FLIGHT_NUMBER", "ORIGIN_AIRPORT", "SCHEDULED_DEPARTURE"],
             keep="first", maintain_order=True).select(KEEP_COLUMNS)
    out = data_path(cfg, "interim_dir") / "bts_flights.parquet"
    df.write_parquet(out)
    print(f"Wrote {df.height:,} scheduled flights from {len(paths)} months to {out}; "
          f"delay rate (completed): {df['IS_DELAYED'].mean():.3f}")


if __name__ == "__main__":
    main()
