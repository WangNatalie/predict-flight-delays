"""Map October numeric airport IDs to IATA codes, remove post-flight (leakage) columns, and add the IS_DELAYED label.

Cancelled and diverted flights stay in this output: they were in the published schedule, so the
schedule-based features (airport congestion, aircraft legs) must count them. features/build.py
removes them before training.
"""

import polars as pl

from delay_ahead.config import ROOT, data_path, load_config

LEAKAGE_COLUMNS = [
    "DEPARTURE_TIME", "DEPARTURE_DELAY", "TAXI_OUT", "WHEELS_OFF", "ELAPSED_TIME", "AIR_TIME",
    "WHEELS_ON", "TAXI_IN", "ARRIVAL_TIME", "ARRIVAL_DELAY", "AIR_SYSTEM_DELAY", "SECURITY_DELAY",
    "AIRLINE_DELAY", "LATE_AIRCRAFT_DELAY", "WEATHER_DELAY", "CANCELLATION_REASON",
]

KEEP_COLUMNS = [
    "YEAR", "MONTH", "DAY", "DAY_OF_WEEK", "AIRLINE", "FLIGHT_NUMBER", "TAIL_NUMBER",
    "ORIGIN_AIRPORT", "DESTINATION_AIRPORT", "SCHEDULED_DEPARTURE", "SCHEDULED_ARRIVAL",
    "SCHEDULED_TIME", "DISTANCE", "CANCELLED", "DIVERTED", "IS_DELAYED",
]


def _vote(pairs: pl.DataFrame, use_origin: pl.Expr, use_dest: pl.Expr) -> pl.DataFrame:
    votes = pl.concat([
        pairs.filter(use_origin).select(
            pl.col("ORIGIN_AIRPORT").alias("ID"), pl.col("ORIGIN_AIRPORT_CODE").alias("CODE"), "n"
        ),
        pairs.filter(use_dest).select(
            pl.col("DESTINATION_AIRPORT").alias("ID"), pl.col("DESTINATION_AIRPORT_CODE").alias("CODE"), "n"
        ),
    ]).group_by("ID", "CODE").agg(pl.col("n").sum())
    return votes.sort("n", descending=True).unique("ID", keep="first").select("ID", "CODE")


def october_airport_map(flights: pl.DataFrame) -> dict[str, str]:
    """Learn numeric ID -> IATA code from Sep/Nov flights with the same airline, flight number, and distance.

    The first vote is noisy for small airports that share flight numbers with a hub. The second
    pass counts a vote only if the airport at the other end of the flight already matches.
    """
    keys = ["AIRLINE", "FLIGHT_NUMBER", "DISTANCE"]
    route = ["ORIGIN_AIRPORT", "DESTINATION_AIRPORT"]
    ref = flights.filter(pl.col("MONTH").is_in([9, 11])).select(keys + route).unique()
    october = flights.filter(pl.col("MONTH") == 10).group_by(keys + route).len("n")
    pairs = october.join(ref, on=keys, suffix="_CODE")

    best = _vote(pairs, pl.lit(True), pl.lit(True))
    for _ in range(10):
        mapping = dict(zip(best["ID"], best["CODE"]))
        mapped = pairs.with_columns(
            pl.col("ORIGIN_AIRPORT").replace_strict(mapping, default=None).alias("o_map"),
            pl.col("DESTINATION_AIRPORT").replace_strict(mapping, default=None).alias("d_map"),
        )
        new = _vote(
            mapped,
            use_origin=pl.col("d_map") == pl.col("DESTINATION_AIRPORT_CODE"),
            use_dest=pl.col("o_map") == pl.col("ORIGIN_AIRPORT_CODE"),
        )
        if dict(zip(new["ID"], new["CODE"])) == mapping:
            break
        best = new
    return dict(zip(best["ID"], best["CODE"]))


def lookup_fallback(ids: set[str], lookup: pl.DataFrame, airports: pl.DataFrame) -> dict[str, str]:
    """Map IDs with no vote through the DOT L_AIRPORT_ID table ("City, ST: Name") by first city + state."""
    rows = lookup.filter(pl.col("Code").is_in(list(ids))).with_columns(
        pl.col("Description").str.extract(r"^([^/,]+)", 1).alias("CITY"),
        pl.col("Description").str.extract(r", (\w\w): ", 1).alias("STATE"),
    )
    matches = rows.join(airports.select("IATA_CODE", "CITY", "STATE"), on=["CITY", "STATE"])
    unique = matches.filter(pl.len().over("Code") == 1)
    return dict(zip(unique["Code"], unique["IATA_CODE"]))


def clean(flights: pl.DataFrame, airports: pl.DataFrame, lookup: pl.DataFrame) -> pl.DataFrame:
    airport_codes = set(airports["IATA_CODE"])
    mapping = october_airport_map(flights)
    october = flights.filter(pl.col("MONTH") == 10)
    missing = (set(october["ORIGIN_AIRPORT"]) | set(october["DESTINATION_AIRPORT"])) - set(mapping)
    fallback = lookup_fallback(missing, lookup, airports)
    mapping |= fallback
    is_numeric = pl.col("ORIGIN_AIRPORT").str.contains(r"^\d+$")
    flights = flights.with_columns(
        pl.when(is_numeric).then(pl.col(c).replace_strict(mapping, default=None)).otherwise(pl.col(c)).alias(c)
        for c in ["ORIGIN_AIRPORT", "DESTINATION_AIRPORT"]
    )
    unmapped = flights.height
    flights = flights.filter(
        pl.col("ORIGIN_AIRPORT").is_in(airport_codes) & pl.col("DESTINATION_AIRPORT").is_in(airport_codes)
    )
    unmapped -= flights.height

    completed = (pl.col("CANCELLED") == 0) & (pl.col("DIVERTED") == 0)
    flights = flights.with_columns(
        pl.when(completed).then((pl.col("ARRIVAL_DELAY") >= 15).cast(pl.Int8)).alias("IS_DELAYED")
    )

    before = flights.height
    flights = flights.unique(
        ["YEAR", "MONTH", "DAY", "AIRLINE", "FLIGHT_NUMBER", "ORIGIN_AIRPORT", "SCHEDULED_DEPARTURE"],
        keep="first", maintain_order=True,
    )
    print(f"October IDs mapped: {len(mapping)} ({len(fallback)} from lookup table); rows dropped (unknown airport): {unmapped:,}; "
          f"duplicates dropped: {before - flights.height:,}")
    return flights.drop(LEAKAGE_COLUMNS).select(KEEP_COLUMNS)


def main() -> None:
    cfg = load_config()
    interim = data_path(cfg, "interim_dir")
    raw = data_path(cfg, "raw_dir")
    flights = pl.read_parquet(interim / "flights_raw.parquet")
    airports = pl.read_csv(raw / "airports.csv")
    # One airport name in this BTS file is Latin-1, not UTF-8
    lookup = pl.read_csv(ROOT / cfg["data"]["airport_id_lookup"], schema_overrides={"Code": pl.Utf8},
                         encoding="utf8-lossy")
    out = clean(flights, airports, lookup)
    out.write_parquet(interim / "flights_clean.parquet")
    print(f"Wrote {out.height:,} scheduled flights; delay rate (completed): {out['IS_DELAYED'].mean():.3f}")


if __name__ == "__main__":
    main()
