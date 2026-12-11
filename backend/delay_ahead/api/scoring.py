"""The scorer the API calls. `ModelScorer` serves batch-scored flights (inference/batch_score.py) and runs
the final model live for what-if changes. `SampleScorer` serves 66 made-up flights for tests and for a
checkout without data files (or with DELAY_AHEAD_SAMPLE=1).
"""
from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path

import polars as pl

from delay_ahead.api.reference import HEATMAP_AIRPORTS, HEATMAP_HOURS
from delay_ahead.config import ROOT, load_config

FEATURES = ["DEP_HOUR", "ORIGIN_VOLUME", "DEST_VOLUME", "LEG_OF_DAY", "ROUTE_RATE",
            "AIRLINE", "DISTANCE", "MONTH", "DAY_OF_WEEK"]


def hhmm_to_minutes(hhmm: int) -> int:
    return (hhmm // 100) * 60 + hhmm % 100


def minutes_to_hhmm(minutes: int) -> int:
    minutes %= 1440
    return (minutes // 60) * 100 + minutes % 60


@dataclass
class Explanation:
    probability: float
    contributions: dict[str, float]  # probability points; sum + base_value = probability
    base_value: float


class SampleScorer:
    """Placeholder until the real model is wired in. Not a trained model."""

    today = date(2015, 12, 16)
    base_value = 0.10  # SHAP base value of the sample scale
    _scale = 0.55      # sample units -> calibrated probability points
    _dow = [0.02, -0.03, -0.02, 0.04, 0.05, -0.06, 0.01]                      # Mon..Sun
    _month = [0, 0.02, 0, -0.02, -0.01, 0.05, 0.05, 0.02, -0.05, -0.04, -0.03, 0.04]  # Jan..Dec
    _leg = 0.045
    _heat_level = {"ORD": 0.15, "ATL": 0.10, "LGA": 0.16, "EWR": 0.16, "DFW": 0.12, "DEN": 0.11, "SFO": 0.13, "LAX": 0.11}

    @staticmethod
    def _hour_curve(hour: float) -> float:
        if hour < 5:
            return 0.03
        return (min(hour, 21) - 5) * 0.03 - ((hour - 21) * 0.04 if hour > 21 else 0)

    @lru_cache
    def _all(self) -> list[dict]:
        return json.loads((Path(__file__).parent / "sample_data" / "sample_flights.json").read_text())

    def flights(self, on: date) -> list[dict]:
        """Sample flights fly every day."""
        return self._all()

    def flight(self, flight_id: str) -> dict | None:
        return next((f for f in self._all() if f["id"] == flight_id), None)

    def dates(self) -> list[str] | None:
        return None

    def valid(self, on: date) -> bool:
        return on.year == 2015

    def explain(self, flight: dict, on: date, dep_minutes: int | None = None, leg: int | None = None) -> Explanation:
        c = dict(flight["sample_contributions"])
        dep0 = hhmm_to_minutes(flight["SCHEDULED_DEPARTURE"])
        if dep_minutes is not None and dep_minutes != dep0:
            c["DEP_HOUR"] += self._hour_curve(dep_minutes / 60) - self._hour_curve(dep0 / 60)
        if leg is not None:
            c["LEG_OF_DAY"] += (leg - flight["LEG_OF_DAY"]) * self._leg
        c["MONTH"] = 0.04 + self._month[on.month - 1] - self._month[11]
        c["DAY_OF_WEEK"] = 0.03 + self._dow[on.weekday()] - self._dow[3]
        scaled = {k: round(c[k] * self._scale, 4) for k in FEATURES}
        p = min(0.8, max(0.02, self.base_value + sum(scaled.values())))
        return Explanation(round(p, 4), scaled, self.base_value)

    def explain_many(self, flight: dict, on: date, deps: list[int], leg: int | None = None) -> list[Explanation]:
        return [self.explain(flight, on, dep, leg) for dep in deps]

    def heatmap(self, on: date) -> list[dict]:
        day = (self._dow[on.weekday()] - self._dow[3]) + (self._month[on.month - 1] - self._month[11])
        rows = []
        for i, code in enumerate(HEATMAP_AIRPORTS):
            level, values = self._heat_level[code], []
            for h in HEATMAP_HOURS:
                v = day + level + (h - 5) * 0.03 + ((i * 7 + h * 3) % 5) * 0.01 - ((h - 20) * 0.06 if h > 20 else 0)
                v = max(0.05, min(0.75, v))
                values.append(round(max(0.02, self.base_value + (v - 0.19) * self._scale), 4))
            rows.append({"airport": code, "values": values})
        return rows


class ModelScorer:
    """Flights and scores from data/processed/scored_flights.parquet; changed inputs are scored live."""

    def __init__(self, processed: Path):
        from delay_ahead.features.build import FEATURES, holiday_table
        from delay_ahead.inference.predict import GROUPS, Model

        self._features, self._groups, self._holidays = FEATURES, list(GROUPS), holiday_table
        self.model = Model()
        self.scored = pl.read_parquet(processed / "scored_flights.parquet")
        self.counts = pl.read_parquet(processed / "hourly_counts.parquet")
        self.base_value = float(self.scored["BASE"][0])
        self._dates = set(self.scored["DATE"].unique())
        demo = load_config()["demo"]["today"]
        self.today = demo if demo in self._dates else min(self._dates)

    @lru_cache(maxsize=64)
    def flights(self, on: date) -> list[dict]:
        rows = self.scored.filter(pl.col("DATE") == on).to_dicts()
        return [{
            "id": r["ID"], "DATE": r["DATE"], **{k: r[k] for k in (
                "AIRLINE", "FLIGHT_NUMBER", "TAIL_NUMBER", "ORIGIN_AIRPORT", "DESTINATION_AIRPORT",
                "SCHEDULED_DEPARTURE", "SCHEDULED_ARRIVAL", "SCHEDULED_TIME", "DISTANCE", "ROUTE_DELAY_RATE")},
            "LEG_OF_DAY": r["LEG_NUMBER"] or 1,
            "probability": r["PROBABILITY"],
            "contributions": {g: r[f"C_{g}"] for g in self._groups},
            "features": {k: r[k] for k in self._features},
        } for r in rows]

    def flight(self, flight_id: str) -> dict | None:
        try:
            on = datetime.strptime(flight_id.rsplit("-", 1)[1], "%Y%m%d").date()
        except (IndexError, ValueError):
            return None
        return next((f for f in self.flights(on) if f["id"] == flight_id), None)

    def dates(self) -> list[str]:
        return sorted(d.isoformat() for d in self._dates)

    def valid(self, on: date) -> bool:
        return on in self._dates

    @lru_cache(maxsize=256)
    def _hourly(self, on: date, airport: str) -> tuple[list[int], list[int]]:
        dep, arr = [0] * 24, [0] * 24
        for r in self.counts.filter((pl.col("DATE") == on) & (pl.col("AIRPORT") == airport)).iter_rows(named=True):
            dep[r["HOUR"]], arr[r["HOUR"]] = r["DEP"], r["ARR"]
        return dep, arr

    def explain(self, flight: dict, on: date, dep_minutes: int | None = None, leg: int | None = None) -> Explanation:
        dep0 = hhmm_to_minutes(flight["SCHEDULED_DEPARTURE"])
        return self.explain_many(flight, on, [dep0 if dep_minutes is None else dep_minutes], leg)[0]

    @lru_cache(maxsize=128)
    def _holiday_row(self, on: date) -> dict:
        return self._holidays(pl.Series([on])).row(0, named=True)

    def explain_many(self, flight: dict, on: date, deps: list[int], leg: int | None = None) -> list[Explanation]:
        """Scores the flight at each departure minute in one model call."""
        dep0 = hhmm_to_minutes(flight["SCHEDULED_DEPARTURE"])
        unchanged = on == flight["DATE"] and leg in (None, flight["LEG_OF_DAY"])
        rows = [self._row(flight, on, dep, leg) for dep in deps if not (unchanged and dep == dep0)]
        if rows:
            p, base, c = self.model.score(pl.DataFrame(rows, schema_overrides={"LEG_NUMBER": pl.Int64}))
            scored = iter(Explanation(float(p[i]), {g: float(v[i]) for g, v in c.items()}, base) for i in range(len(rows)))
        stored = Explanation(flight["probability"], flight["contributions"], self.base_value)
        return [stored if unchanged and dep == dep0 else next(scored) for dep in deps]

    def _row(self, flight: dict, on: date, dep: int, leg: int | None) -> dict:
        dep0 = hhmm_to_minutes(flight["SCHEDULED_DEPARTURE"])
        x = dict(flight["features"])
        arr = (hhmm_to_minutes(flight["SCHEDULED_ARRIVAL"]) + dep - dep0) % 1440
        holidays = self._holiday_row(on)
        x.update(
            MONTH=on.month, DAY_OF_WEEK=on.isoweekday(), DEP_HOUR=dep // 60, ARR_HOUR=arr // 60,
            MONTH_SIN=math.sin(2 * math.pi * (on.month - 1) / 12), MONTH_COS=math.cos(2 * math.pi * (on.month - 1) / 12),
            DEP_TIME_SIN=math.sin(2 * math.pi * dep / 1440), DEP_TIME_COS=math.cos(2 * math.pi * dep / 1440),
            DAYS_TO_HOLIDAY=holidays["DAYS_TO_HOLIDAY"], DAYS_SINCE_HOLIDAY=holidays["DAYS_SINCE_HOLIDAY"],
        )
        if leg is not None:
            x["LEG_NUMBER"] = leg
        # Counts on the new date and hour; +1 when the flight moves into a slot it was not counted in.
        # A day outside the schedule (a what-if past midnight on the first or last day) has no counts, so use the flight's own day.
        f0 = flight["features"]
        counts_on = on if self.valid(on) else flight["DATE"]
        for col, ratio, airport, hour, hour0, side in (
            ("ORIGIN_DEP_HOUR_COUNT", "ORIGIN_CONGESTION_RATIO", flight["ORIGIN_AIRPORT"], dep // 60, dep0 // 60, 0),
            ("DEST_ARR_HOUR_COUNT", "DEST_CONGESTION_RATIO", flight["DESTINATION_AIRPORT"], arr // 60, f0["ARR_HOUR"], 1),
        ):
            moved = counts_on != flight["DATE"] or hour != hour0
            x[col] = self._hourly(counts_on, airport)[side][hour] + int(moved)
            x[ratio] = x[col] * f0[ratio] / f0[col]  # the airport's busy-hour level is fixed
        return x

    def heatmap(self, on: date) -> list[dict]:
        """Average probability by origin x departure hour for the 8 busiest origins; None where no flights leave."""
        flights = self.flights(on)
        by_origin: dict[str, dict[int, list[float]]] = {}
        for f in flights:
            by_origin.setdefault(f["ORIGIN_AIRPORT"], {}).setdefault(f["SCHEDULED_DEPARTURE"] // 100, []).append(f["probability"])
        busiest = sorted(by_origin, key=lambda a: -sum(map(len, by_origin[a].values())))[:8]
        return [{"airport": a, "values": [round(sum(v) / len(v), 4) if (v := by_origin[a].get(h)) else None
                                          for h in HEATMAP_HOURS]} for a in busiest]


_processed = ROOT / "data" / "processed"
scorer = (ModelScorer(_processed) if (_processed / "scored_flights.parquet").exists() and not os.environ.get("DELAY_AHEAD_SAMPLE")
          else SampleScorer())
REPLAY_DATE = scorer.today  # "today" in the demo
