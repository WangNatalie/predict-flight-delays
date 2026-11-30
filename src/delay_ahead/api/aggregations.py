"""Builds API responses: scored flight lists, the flight alert, /dashboard/summary KPIs and the
airport-by-hour risk matrix, and what-if re-scoring for /predict.

Flights come from `sample_data/sample_flights.json` until batch scoring writes the real
held-out flights (same flights.csv column names). Swap `load_flights()` to read that file.
"""
from __future__ import annotations

import json
from datetime import date
from functools import lru_cache
from pathlib import Path

from delay_ahead.api.reference import AIRLINES, AIRPORTS, HEATMAP_HOURS, THRESHOLD_DEFINITION
from delay_ahead.api.scoring import hhmm_to_minutes, minutes_to_hhmm, scorer
from delay_ahead.inference import explain
from delay_ahead.inference.actions import gate_actions, planner_actions, risk_tier

SAMPLE_FILE = Path(__file__).parent / "sample_data" / "sample_flights.json"


@lru_cache
def load_flights() -> list[dict]:
    return json.loads(SAMPLE_FILE.read_text())


def get_flight(flight_id: str) -> dict | None:
    return next((f for f in load_flights() if f["id"] == flight_id), None)


def hhmm_label(hhmm: int) -> str:
    return f"{hhmm // 100:02d}:{hhmm % 100:02d}"


def summary_row(f: dict, on: date) -> dict:
    """One scored flight for lists (planner table, gate watchlist)."""
    ex = scorer.explain(f, on)
    tier = risk_tier(ex.probability)
    reasons = explain.top_drivers(explain.drivers(ex.contributions, f, on), tier)
    al = AIRLINES[f["AIRLINE"]]
    return {
        "id": f["id"], "date": on.isoformat(),
        "airline": f["AIRLINE"], "airline_name": al[0], "airline_short": al[1],
        "flight_number": f["FLIGHT_NUMBER"], "tail_number": f["TAIL_NUMBER"],
        "origin": f["ORIGIN_AIRPORT"], "origin_name": AIRPORTS[f["ORIGIN_AIRPORT"]],
        "destination": f["DESTINATION_AIRPORT"], "destination_name": AIRPORTS[f["DESTINATION_AIRPORT"]],
        "scheduled_departure": f["SCHEDULED_DEPARTURE"], "scheduled_departure_label": hhmm_label(f["SCHEDULED_DEPARTURE"]),
        "scheduled_arrival": f["SCHEDULED_ARRIVAL"], "scheduled_arrival_label": hhmm_label(f["SCHEDULED_ARRIVAL"]),
        "scheduled_time": f["SCHEDULED_TIME"], "distance": f["DISTANCE"], "leg_of_day": f["LEG_OF_DAY"],
        "route_delay_rate": f["ROUTE_DELAY_RATE"],
        "delay_probability": round(ex.probability, 3), "risk_tier": tier,
        "main_reason": reasons[0]["label"], "suggested_action": planner_actions(tier)[0],
    }


def alert(f: dict, on: date) -> dict:
    """Full detail for the planner flight drawer and the gate agent alert card."""
    ex = scorer.explain(f, on)
    row = summary_row(f, on)
    all_drivers = explain.drivers(ex.contributions, f, on)
    return {
        **row,
        "base_rate": ex.base_value,
        "top_drivers": explain.top_drivers(all_drivers, row["risk_tier"]),
        "contributions": all_drivers,
        "planner_actions": planner_actions(row["risk_tier"]),
        "gate_actions": gate_actions(row["risk_tier"]),
    }


def filter_flights(on: date, airline: str | None = None, airport: str | None = None, origin: str | None = None,
                   hour: int | None = None, dep_from: int | None = None, dep_to: int | None = None,
                   tier: str | None = None, q: str | None = None) -> list[dict]:
    rows = []
    terms = [t for t in (q or "").lower().replace("→", " ").replace("-", " ").split() if t]
    for f in load_flights():
        dep = f["SCHEDULED_DEPARTURE"]
        if airline and f["AIRLINE"] != airline:
            continue
        if airport and airport not in (f["ORIGIN_AIRPORT"], f["DESTINATION_AIRPORT"]):
            continue
        if origin and f["ORIGIN_AIRPORT"] != origin:
            continue
        if hour is not None and dep // 100 != hour:
            continue
        if dep_from is not None and dep < dep_from:
            continue
        if dep_to is not None and dep > dep_to:
            continue
        row = summary_row(f, on)
        if tier and row["risk_tier"] != tier:
            continue
        if terms:
            hay = " ".join([f["id"], f["AIRLINE"], str(f["FLIGHT_NUMBER"]), f["ORIGIN_AIRPORT"], f["DESTINATION_AIRPORT"],
                            row["origin_name"], row["destination_name"], row["airline_short"]]).lower()
            if not all(t in hay for t in terms):
                continue
        rows.append(row)
    return rows


SORT_KEYS = {
    "probability": lambda r: r["delay_probability"],
    "departure": lambda r: r["scheduled_departure"],
    "flight": lambda r: (r["airline"], r["flight_number"]),
}


def dashboard_summary(on: date, airline: str | None, airport: str | None, hour: int | None,
                      origin: str | None = None) -> dict:
    rows = filter_flights(on, airline=airline, airport=airport, origin=origin, hour=hour)
    n = len(rows)
    high = [r for r in rows if r["risk_tier"] == "High"]
    heat = scorer.heatmap(on)
    # If the planner filtered to a heatmap airport, the riskiest hour is for that airport only.
    peak_rows = [r for r in heat if r["airport"] in (origin, airport)] or heat
    peak = max(((r["airport"], h, v) for r in peak_rows for h, v in zip(HEATMAP_HOURS, r["values"])), key=lambda t: t[2])
    return {
        "date": on.isoformat(),
        "total_flights": n,
        "airlines_count": len({r["airline"] for r in rows}),
        "high_risk_count": len(high),
        "high_risk_share": round(len(high) / n, 4) if n else 0,
        "avg_delay_probability": round(sum(r["delay_probability"] for r in rows) / n, 4) if n else None,
        "avg_route_delay_rate": round(sum(r["route_delay_rate"] for r in rows) / n, 4) if n else None,
        "tier_counts": {t: sum(1 for r in rows if r["risk_tier"] == t) for t in ("Low", "Medium", "High")},
        "peak": {"airport": peak[0], "airport_name": AIRPORTS[peak[0]], "hour": peak[1], "delay_probability": peak[2]},
        "heatmap": {"hours": HEATMAP_HOURS, "rows": [{**r, "airport_name": AIRPORTS[r["airport"]]} for r in heat]},
    }


def predict(f: dict, on: date, dep_hhmm: int | None, leg: int | None) -> dict:
    """What-if scoring: the scheduled flight vs. the same flight with new inputs."""
    ref = scorer.reference_date
    dep0 = hhmm_to_minutes(f["SCHEDULED_DEPARTURE"])
    dep_min = hhmm_to_minutes(dep_hhmm) if dep_hhmm is not None else dep0
    leg = leg if leg is not None else f["LEG_OF_DAY"]
    base = scorer.explain(f, ref)
    new = scorer.explain(f, on, dep_minutes=dep_min, leg=leg)
    tier = risk_tier(new.probability)
    new_dep = minutes_to_hhmm(dep_min)
    tz = (hhmm_to_minutes(f["SCHEDULED_ARRIVAL"]) - dep0 - f["SCHEDULED_TIME"]) % 1440  # keep the time-zone shift
    new_arr = minutes_to_hhmm(dep_min + f["SCHEDULED_TIME"] + tz)
    curve = []
    for h in range(24):
        p = scorer.explain(f, on, dep_minutes=h * 60 + dep_min % 60, leg=leg).probability
        curve.append({"hour": h, "delay_probability": p, "risk_tier": risk_tier(p)})
    lo, hi = max(5, dep0 // 60 - 4), min(23, dep0 // 60 + 4)
    best = min([c for c in curve if lo <= c["hour"] <= hi] or curve, key=lambda c: c["delay_probability"])
    al = AIRLINES[f["AIRLINE"]]
    return {
        "flight_summary": {"id": f["id"], "airline": f["AIRLINE"], "airline_short": al[1], "flight_number": f["FLIGHT_NUMBER"],
                           "route": f"{f['ORIGIN_AIRPORT']} -> {f['DESTINATION_AIRPORT']}",
                           "scheduled_departure": hhmm_label(new_dep), "day_of_week": explain.DAYS[on.weekday()]},
        "prediction": {"delay_probability": new.probability, "risk_tier": tier, "threshold_definition": THRESHOLD_DEFINITION},
        "scheduled": {"date": ref.isoformat(), "scheduled_departure": f["SCHEDULED_DEPARTURE"], "leg_of_day": f["LEG_OF_DAY"],
                      "delay_probability": base.probability, "risk_tier": risk_tier(base.probability)},
        "base_rate": new.base_value,
        "contributions": [{"feature": k, "column": explain.COLUMNS[k], "scheduled": base.contributions[k], "changed": new.contributions[k]}
                          for k in new.contributions],
        "top_drivers": explain.top_drivers(explain.drivers(new.contributions, f, on, new_dep, leg), tier),
        "recommended_actions": gate_actions(tier),
        "model_input": {
            "MONTH": on.month, "DAY": on.day, "DAY_OF_WEEK": on.isoweekday(), "AIRLINE": f["AIRLINE"],
            "FLIGHT_NUMBER": f["FLIGHT_NUMBER"], "TAIL_NUMBER": f["TAIL_NUMBER"],
            "ORIGIN_AIRPORT": f["ORIGIN_AIRPORT"], "DESTINATION_AIRPORT": f["DESTINATION_AIRPORT"],
            "SCHEDULED_DEPARTURE": new_dep, "SCHEDULED_ARRIVAL": new_arr, "SCHEDULED_TIME": f["SCHEDULED_TIME"],
            "DISTANCE": f["DISTANCE"], "LEG_OF_DAY": leg,
        },
        "hourly_curve": curve,
        "best_nearby": best,
    }
