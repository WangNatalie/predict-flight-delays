"""The scorer the API calls. This is the one place the trained model plugs in.

`SampleScorer` serves 66 made-up but realistic flights (sample_data/sample_flights.json)
so the frontend works before batch scoring is done. Its probabilities are scaled to the
real model's calibrated range (High ≈ top 10% at ≥ 0.29).

To use the real model, write a `ModelScorer` with the same two methods:
- `explain(flight, on, dep_minutes=None, leg=None) -> Explanation`: load `models/final`,
  build the feature row (with the overrides for the what-if simulator), run the calibrated
  LightGBM and group `pred_contrib=True` SHAP values into `explain.COLUMNS` keys.
- `heatmap(on) -> [{"airport", "values"}]`: average scored probability by origin x hour.
Then set `scorer = ModelScorer()` at the bottom of this file.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from delay_ahead.api.reference import HEATMAP_AIRPORTS, HEATMAP_HOURS, REPLAY_DATE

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

    reference_date = REPLAY_DATE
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


scorer = SampleScorer()
