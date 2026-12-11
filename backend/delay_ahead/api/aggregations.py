"""Builds API responses: scored flight lists, the flight alert, /dashboard/summary KPIs and the
airport-by-hour risk matrix, and what-if re-scoring for /predict. Flights come from `scoring.scorer`.
"""
from __future__ import annotations

import random
import zlib
from datetime import date, timedelta
from functools import lru_cache

from delay_ahead.api.reference import AIRPORTS, HEATMAP_HOURS, THRESHOLD_DEFINITION, airline_name
from delay_ahead.api.scoring import REPLAY_DATE, hhmm_to_minutes, minutes_to_hhmm, scorer
from delay_ahead.inference import explain
from delay_ahead.inference.actions import gate_actions, planner_actions, risk_tier

def load_flights(on: date = REPLAY_DATE) -> list[dict]:
    return scorer.flights(on)


def get_flight(flight_id: str) -> dict | None:
    return scorer.flight(flight_id)


def hhmm_label(hhmm: int) -> str:
    return f"{hhmm // 100:02d}:{hhmm % 100:02d}"


def summary_row(f: dict, on: date) -> dict:
    """One scored flight for lists (planner table, gate watchlist)."""
    ex = scorer.explain(f, on)
    tier = risk_tier(ex.probability)
    reasons = flight_first(explain.top_drivers(sharpen(explain.drivers(ex.contributions, f, on), f, on), tier))
    return {
        "id": f["id"], "date": on.isoformat(),
        "airline": f["AIRLINE"], "airline_name": airline_name(f["AIRLINE"]),
        "flight_number": f["FLIGHT_NUMBER"], "tail_number": f["TAIL_NUMBER"],
        "origin": f["ORIGIN_AIRPORT"], "origin_name": AIRPORTS[f["ORIGIN_AIRPORT"]],
        "destination": f["DESTINATION_AIRPORT"], "destination_name": AIRPORTS[f["DESTINATION_AIRPORT"]],
        "scheduled_departure": f["SCHEDULED_DEPARTURE"], "scheduled_departure_label": hhmm_label(f["SCHEDULED_DEPARTURE"]),
        "scheduled_arrival": f["SCHEDULED_ARRIVAL"], "scheduled_arrival_label": hhmm_label(f["SCHEDULED_ARRIVAL"]),
        "scheduled_time": f["SCHEDULED_TIME"], "distance": f["DISTANCE"], "leg_of_day": f["LEG_OF_DAY"],
        "route_delay_rate": f["ROUTE_DELAY_RATE"],
        "delay_probability": round(ex.probability, 3), "risk_tier": tier,
        "main_reason": reasons[0]["label"],
        **impact(f, on, ex.probability),
    }


@lru_cache(maxsize=16)
def _hour_risk(on: date) -> tuple[dict[tuple[str, int], float], float]:
    """Average predicted risk per (origin, departure hour), and for the whole day."""
    groups: dict[tuple[str, int], list[float]] = {}
    for g in scorer.flights(on):
        groups.setdefault((g["ORIGIN_AIRPORT"], g["SCHEDULED_DEPARTURE"] // 100), []).append(scorer.explain(g, on).probability)
    every = [p for ps in groups.values() for p in ps]
    return {k: sum(v) / len(v) for k, v in groups.items()}, sum(every) / len(every)


SAME_FOR_ALL = ("MONTH", "DAY_OF_WEEK", "AIRLINE")


def flight_first(reasons: list[dict]) -> list[dict]:
    """Reasons that apply to every flight that day (e.g. "December holiday travel", or the airline in a
    one-airline demo) do not tell flights apart, so they go last."""
    return sorted(reasons, key=lambda d: d["feature"] in SAME_FOR_ALL)


def sharpen(drivers: list[dict], f: dict, on: date) -> list[dict]:
    """Compare the departure hour with today: "5-6 PM at O'Hare: about 1 in 3 flights expected late".
    Only when that hour is riskier than the day, and only for the flight's real time (not what-if changes)."""
    hour = f["SCHEDULED_DEPARTURE"] // 100
    by_hour, day = _hour_risk(on)
    here = by_hour.get((f["ORIGIN_AIRPORT"], hour))
    if here is None or explain.one_in(here) == explain.one_in(day) or here < day:
        return drivers
    label = (f"{_hour_label(hour)} at {AIRPORTS.get(f['ORIGIN_AIRPORT'], f['ORIGIN_AIRPORT'])}: about {explain.one_in(here)} flights "
             "expected late")
    return [{**d, "label": label} if d["feature"] == "DEP_HOUR" else d for d in drivers]


def _hour_label(h: int) -> str:
    def lab(x: int) -> str:
        return f"{x % 12 or 12} {'AM' if x % 24 < 12 else 'PM'}"
    start, end = lab(h), lab(h + 1)
    return f"{start.split()[0]}–{end}" if start.split()[1] == end.split()[1] else f"{start}–{end}"


@lru_cache(maxsize=16)
def _planes(on: date) -> dict[str, list[dict]]:
    """Each plane's flights on one day, in departure order."""
    planes: dict[str, list[dict]] = {}
    for g in scorer.flights(on):
        if g["TAIL_NUMBER"]:
            planes.setdefault(g["TAIL_NUMBER"], []).append(g)
    return {t: sorted(legs, key=lambda g: g["SCHEDULED_DEPARTURE"]) for t, legs in planes.items()}


def plane_day(f: dict, on: date) -> dict:
    """The same plane's flights before and after this one (schedule data, not the model)."""
    legs = _planes(on).get(f["TAIL_NUMBER"], [])
    i = next((k for k, g in enumerate(legs) if g["id"] == f["id"]), None)
    if i is None:
        return {"later_flights": [], "next_turn_minutes": None, "inbound": None}
    later, prev = legs[i + 1:], legs[i - 1] if i else None
    arr = hhmm_to_minutes(f["SCHEDULED_ARRIVAL"])
    turn = None
    if later and later[0]["ORIGIN_AIRPORT"] == f["DESTINATION_AIRPORT"] and arr >= hhmm_to_minutes(f["SCHEDULED_DEPARTURE"]):
        turn = hhmm_to_minutes(later[0]["SCHEDULED_DEPARTURE"]) - arr
        if turn < 0:  # BTS tail numbers show the plane that flew, so after a swap the times can overlap
            turn = None
    return {
        "later_flights": [{"flight": f"{g['AIRLINE']} {g['FLIGHT_NUMBER']}", "to": AIRPORTS.get(g["DESTINATION_AIRPORT"], g["DESTINATION_AIRPORT"]),
                           "departs": hhmm_label(g["SCHEDULED_DEPARTURE"])} for g in later],
        "next_turn_minutes": turn,
        "inbound": prev and prev["DESTINATION_AIRPORT"] == f["ORIGIN_AIRPORT"] and {
            "flight": f"{prev['AIRLINE']} {prev['FLIGHT_NUMBER']}", "from": AIRPORTS.get(prev["ORIGIN_AIRPORT"], prev["ORIGIN_AIRPORT"]),
            "lands": hhmm_label(prev["SCHEDULED_ARRIVAL"])} or None,
    }


SHORT_TURN_MINUTES = 45


def impact(f: dict, on: date, probability: float) -> dict:
    """How far a delay would spread: later flights of the same plane. Priority = risk x (1 + later flights)."""
    plane = plane_day(f, on)
    n, turn = len(plane["later_flights"]), plane["next_turn_minutes"]
    parts = [f"{n} more flight{'s' if n != 1 else ''} on this plane today" if n else "Last flight of the day for this plane"]
    if turn is not None and turn < SHORT_TURN_MINUTES:
        parts.append(f"only {turn} min to turn around")
    return {"later_flights_count": n, "priority": round(probability * (1 + n), 3), "impact": " · ".join(parts)}


def planner_steps(tier: str, plane: dict) -> list[str]:
    """Planner actions that name the flights involved; the tier playbook fills the gaps."""
    nxt, turn, n = (plane["later_flights"] or [None])[0], plane["next_turn_minutes"], len(plane["later_flights"])
    if tier == "Low":
        return planner_actions(tier)
    steps = []
    if nxt and turn is not None and turn < SHORT_TURN_MINUTES:
        steps.append(f"Add turnaround time before {nxt['flight']} to {nxt['to']} (now {turn} min)" if tier == "High"
                     else f"Watch the {turn} min turnaround before {nxt['flight']} to {nxt['to']}")
    if tier == "High":
        steps.append(f"Have a backup crew or spare plane ready: this plane has {n} more flight{'s' if n != 1 else ''} today" if n
                     else "Assign a backup crew")
    else:
        steps.append("Let the standby crew know")
    return steps


def gate_steps(tier: str, plane: dict, connecting: list[dict]) -> list[str]:
    """Gate actions that name the passengers and the incoming flight; the tier playbook fills the gaps."""
    if tier == "Low":
        return gate_actions(tier)
    tight, inb = sum(c["tight"] for c in connecting), plane["inbound"]
    people = f"{tight} passenger{'s' if tight != 1 else ''} connecting in under {TIGHT_CONNECTION_MINUTES} min"
    if tier == "Medium":
        return ([f"Find the {people}"] if tight else []) + ["Have a standby announcement ready"]
    return ([f"Warn the {people}", "Offer them early rebooking"] if tight else []) + [
        "Coordinate a gate hold if needed",
        f"Check that {inb['flight']} from {inb['from']} lands on time" if inb else "Check the incoming plane is on time"]


def alert(f: dict, on: date) -> dict:
    """Full detail for the planner flight drawer and the gate agent alert card."""
    ex = scorer.explain(f, on)
    row = summary_row(f, on)
    all_drivers = sharpen(explain.drivers(ex.contributions, f, on), f, on)
    plane, connecting = plane_day(f, on), connections(f, on)
    return {
        **row,
        "base_rate": ex.base_value,
        "top_drivers": flight_first(explain.top_drivers(all_drivers, row["risk_tier"])),
        "contributions": all_drivers,
        "planner_actions": planner_steps(row["risk_tier"], plane),
        "gate_actions": gate_steps(row["risk_tier"], plane, connecting),
        "connections": connecting,
        "plane_today": plane,
    }


TIGHT_CONNECTION_MINUTES = 45


def connections(f: dict, on: date) -> list[dict]:
    """Made-up connecting passengers (from a shared pool of 300) on real flights that leave the destination
    25 min to 4 h after this flight lands. Both times are local at the destination. The same flight always gets the same passengers."""
    arr, dep = hhmm_to_minutes(f["SCHEDULED_ARRIVAL"]), hhmm_to_minutes(f["SCHEDULED_DEPARTURE"])
    if arr < dep:  # lands after midnight
        return []
    options = [g for g in scorer.flights(on) if g["ORIGIN_AIRPORT"] == f["DESTINATION_AIRPORT"]
               and g["DESTINATION_AIRPORT"] != f["ORIGIN_AIRPORT"] and 25 <= hhmm_to_minutes(g["SCHEDULED_DEPARTURE"]) - arr <= 240]
    if not options:
        return []
    rng = random.Random(zlib.crc32(f["id"].encode()))
    people = rng.sample(range(1, 301), rng.randint(4, 10))
    rows = []
    for n in people:
        g = rng.choices(options, weights=[1 / (hhmm_to_minutes(o["SCHEDULED_DEPARTURE"]) - arr) for o in options])[0]  # passengers book short connections more often
        gap = hhmm_to_minutes(g["SCHEDULED_DEPARTURE"]) - arr
        rows.append({"passenger": f"Passenger {n}", "seat": f"{rng.randint(6, 34)}{rng.choice('ABCDEF')}",
                     "next_flight": f"{g['AIRLINE']} {g['FLIGHT_NUMBER']}", "next_destination": AIRPORTS.get(g["DESTINATION_AIRPORT"], g["DESTINATION_AIRPORT"]),
                     "next_departure_label": hhmm_label(g["SCHEDULED_DEPARTURE"]), "connection_minutes": gap,
                     "tight": gap < TIGHT_CONNECTION_MINUTES})
    return sorted(rows, key=lambda r: r["connection_minutes"])


def filter_flights(on: date, airline: str | None = None, airport: str | None = None, origin: str | None = None,
                   hour: int | None = None, dep_from: int | None = None, dep_to: int | None = None,
                   tier: str | None = None, q: str | None = None) -> list[dict]:
    rows = []
    terms = [t for t in (q or "").lower().replace("→", " ").replace("-", " ").split() if t]
    for f in load_flights(on):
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
                            row["origin_name"], row["destination_name"], row["airline_name"]]).lower()
            if not all(t in hay for t in terms):
                continue
        rows.append(row)
    return rows


SORT_KEYS = {
    "probability": lambda r: r["delay_probability"],
    "priority": lambda r: (r["priority"], r["delay_probability"]),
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
    peak = max(((r["airport"], h, v) for r in peak_rows for h, v in zip(HEATMAP_HOURS, r["values"]) if v is not None),
               key=lambda t: t[2], default=None)
    return {
        "date": on.isoformat(),
        "total_flights": n,
        "airlines_count": len({r["airline"] for r in rows}),
        "high_risk_count": len(high),
        "high_risk_share": round(len(high) / n, 4) if n else 0,
        "avg_delay_probability": round(sum(r["delay_probability"] for r in rows) / n, 4) if n else None,
        "avg_route_delay_rate": round(sum(r["route_delay_rate"] for r in rows) / n, 4) if n else None,
        "tier_counts": {t: sum(1 for r in rows if r["risk_tier"] == t) for t in ("Low", "Medium", "High")},
        "peak": peak and {"airport": peak[0], "airport_name": AIRPORTS[peak[0]], "hour": peak[1], "delay_probability": peak[2]},
        "heatmap": {"hours": HEATMAP_HOURS, "rows": [{**r, "airport_name": AIRPORTS[r["airport"]]} for r in heat]},
    }


MIN_TURN_MINUTES = 30
NEARBY_HOURS = 4  # What-if: best departure hour within this many hours of the scheduled time


def aircraft_conflicts(f: dict, on: date, dep_min: int, arr_min: int) -> list[str]:
    """Warnings when a new time leaves less than MIN_TURN_MINUTES around the same plane's previous or next flight.
    Both times are local at the shared airport, so they compare directly. Times are minutes from midnight of `on`
    (the flight's own date), so they can be below 0 or past 1440 when the flight moves across midnight."""
    if on != f.get("DATE", REPLAY_DATE) or not f.get("TAIL_NUMBER"):
        return []
    dep0 = hhmm_to_minutes(f["SCHEDULED_DEPARTURE"])
    plane = sorted((g for g in scorer.flights(on) if g["TAIL_NUMBER"] == f["TAIL_NUMBER"] and g["id"] != f["id"]),
                   key=lambda g: hhmm_to_minutes(g["SCHEDULED_DEPARTURE"]))
    before = [g for g in plane if hhmm_to_minutes(g["SCHEDULED_DEPARTURE"]) < dep0 and g["DESTINATION_AIRPORT"] == f["ORIGIN_AIRPORT"]]
    after = [g for g in plane if hhmm_to_minutes(g["SCHEDULED_DEPARTURE"]) > dep0 and g["ORIGIN_AIRPORT"] == f["DESTINATION_AIRPORT"]]
    out = []
    if before and (land := hhmm_to_minutes(before[-1]["SCHEDULED_ARRIVAL"])) > hhmm_to_minutes(before[-1]["SCHEDULED_DEPARTURE"]) \
            and dep_min < land + MIN_TURN_MINUTES:
        g = before[-1]
        out.append(f"This plane lands at {AIRPORTS[f['ORIGIN_AIRPORT']]} from {AIRPORTS[g['ORIGIN_AIRPORT']]} at "
                   f"{hhmm_label(g['SCHEDULED_ARRIVAL'])} ({g['AIRLINE']} {g['FLIGHT_NUMBER']}). "
                   f"With {MIN_TURN_MINUTES} min to turn it around, it can leave at {hhmm_label(minutes_to_hhmm(land + MIN_TURN_MINUTES))} at the earliest.")
    if after and arr_min + MIN_TURN_MINUTES > (leave := hhmm_to_minutes(after[0]["SCHEDULED_DEPARTURE"])):
        g = after[0]
        out.append(f"This plane's next flight, {g['AIRLINE']} {g['FLIGHT_NUMBER']} to {AIRPORTS[g['DESTINATION_AIRPORT']]}, leaves at "
                   f"{hhmm_label(g['SCHEDULED_DEPARTURE'])}, so this flight must land by {hhmm_label(minutes_to_hhmm(leave - MIN_TURN_MINUTES))}. "
                   f"With this change it lands at {hhmm_label(minutes_to_hhmm(arr_min))}{' the next day' if arr_min >= 1440 else ''}.")
    return out


SHIFT_LIMIT_MINUTES = 12 * 60  # What-if: move a flight at most this far, so an 11 PM flight can go to 1 AM


def _score_minutes(f: dict, ref: date, minutes: list[int], leg: int) -> list:
    """Score departure times given as minutes from midnight of the flight's own date; times past midnight
    (or before it) are scored on the next (or previous) day. One model call per day."""
    by_day: dict[int, list[int]] = {}
    for i, m in enumerate(minutes):
        by_day.setdefault(m // 1440, []).append(i)
    out: list = [None] * len(minutes)
    for offset, idx in by_day.items():
        for i, ex in zip(idx, scorer.explain_many(f, ref + timedelta(days=offset), [minutes[i] % 1440 for i in idx], leg)):
            out[i] = ex
    return out


def predict(f: dict, shift: int = 0, leg: int | None = None, ref: date | None = None) -> dict:
    """What-if scoring: the scheduled flight vs. the same flight moved by `shift` minutes and/or flown as another trip of the day.
    `ref` is the flight's day; only used for sample flights, which fly every day and have no DATE."""
    ref = f.get("DATE") or ref or REPLAY_DATE
    dep0 = hhmm_to_minutes(f["SCHEDULED_DEPARTURE"])
    dep_min = dep0 + shift
    on = ref + timedelta(days=dep_min // 1440)
    leg = leg if leg is not None else f["LEG_OF_DAY"]
    base = scorer.explain(f, ref)
    # 24 hourly bars around the scheduled time, at the chosen minute past the hour
    window = [(dep0 // 60 - 12 + h) * 60 + dep_min % 60 for h in range(24)]
    new, *hours = _score_minutes(f, ref, [dep_min] + window, leg)
    tier = risk_tier(new.probability)
    new_dep = minutes_to_hhmm(dep_min)
    tz = (hhmm_to_minutes(f["SCHEDULED_ARRIVAL"]) - dep0 - f["SCHEDULED_TIME"]) % 1440  # keep the time-zone shift
    new_arr = minutes_to_hhmm(dep_min + f["SCHEDULED_TIME"] + tz)
    curve = []
    for m, ex in zip(window, hours):
        p = ex.probability
        curve.append({"minutes": m, "hour": (m // 60) % 24, "day_offset": m // 1440, "delay_probability": p, "risk_tier": risk_tier(p)})
    near = [c for c in curve if abs(c["minutes"] // 60 - dep0 // 60) <= NEARBY_HOURS and c["hour"] >= 5]
    best = min(near or curve, key=lambda c: c["delay_probability"])
    best = {**best, "window_hours": NEARBY_HOURS}
    return {
        "flight_summary": {"id": f["id"], "airline": f["AIRLINE"], "airline_name": airline_name(f["AIRLINE"]), "flight_number": f["FLIGHT_NUMBER"],
                           "route": f"{f['ORIGIN_AIRPORT']} -> {f['DESTINATION_AIRPORT']}",
                           "scheduled_departure": hhmm_label(new_dep), "day_of_week": explain.DAYS[on.weekday()]},
        "prediction": {"date": on.isoformat(), "delay_probability": new.probability, "risk_tier": tier, "threshold_definition": THRESHOLD_DEFINITION},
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
        "aircraft_conflicts": aircraft_conflicts(f, ref, dep_min, dep_min + f["SCHEDULED_TIME"] + tz),
    }
