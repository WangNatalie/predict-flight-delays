"""Tools the chatbot agent can run. They return plain dicts (JSON-safe).

Both tools read flights and scores through api/aggregations.py, the same service the web
app uses, so the chatbot and the UI always show the same numbers. When the real model is
wired into api/scoring.py, these tools pick it up with no change.
"""
from __future__ import annotations

from datetime import date

from delay_ahead.api import aggregations as service
from delay_ahead.api.reference import AIRPORTS, THRESHOLD_DEFINITION
from delay_ahead.api.scoring import scorer
from delay_ahead.inference.actions import TIERS, gate_actions, planner_actions
from delay_ahead.inference.explain import DAYS



def actions_for(tier: str, role: str) -> list[str]:
    """Fixed playbook from inference/actions.py. The LLM never writes actions."""
    return gate_actions(tier) if role == "gate" else planner_actions(tier)


def _time_of_day(hhmm: int) -> str:
    hour = hhmm // 100
    if 5 <= hour < 12:
        return "morning"
    if 12 <= hour < 17:
        return "afternoon"
    return "evening" if hour >= 17 else "night"


def _out_of_range(kind: str, on: date) -> dict | None:
    if not scorer.valid(on):
        dates = scorer.dates()
        span = f"{dates[0]} to {dates[-1]}" if dates else "2015"
        return {"kind": kind, "found": False, "date": on.isoformat(),
                "message": f"The schedule only covers {span}, so there are no flights on {on.isoformat()}."}
    return None


def find_flight(airline: str, flight_number: str | int, on: date) -> dict | None:
    """A flight on one date by airline code and number (e.g. "AA", "1482"); the first leg if it flies several."""
    airline, number = airline.upper(), int(flight_number)
    legs = [f for f in service.load_flights(on) if f["AIRLINE"] == airline and f["FLIGHT_NUMBER"] == number]
    return min(legs, key=lambda f: f["SCHEDULED_DEPARTURE"], default=None)


def flight_labels(airline: str | None = None, limit: int = 3) -> list[str]:
    """A few flights to suggest when a lookup fails: the same airline's if it has any.
    Kept short, because the small LLM picks from the end of long lists."""
    flights = service.load_flights()
    flights = sorted([f for f in flights if f["AIRLINE"] == airline] or flights,
                     key=lambda f: (f["AIRLINE"], f["FLIGHT_NUMBER"]))
    return [f"{f['AIRLINE']} {f['FLIGHT_NUMBER']} {f['ORIGIN_AIRPORT']}→{f['DESTINATION_AIRPORT']}"
            for f in flights[:limit]]


# --- Tool 1: one flight -------------------------------------------------------
def get_flight_risk(airline: str, flight_number: str | int, on: date, role: str, flight_id: str | None = None) -> dict:
    """Risk, top reasons and fixed actions for one flight on one date."""
    if err := _out_of_range("flight_risk", on):
        return err
    flight = service.get_flight(flight_id) if flight_id else find_flight(airline, flight_number, on)
    if flight is None:
        return {"kind": "flight_risk", "found": False, "date": on.isoformat(),
                "message": f"{airline.upper()} {flight_number} is not in the schedule.",
                "suggested_flights": flight_labels(airline.upper())}

    a = service.alert(flight, on)
    return {
        "kind": "flight_risk",
        "found": True,
        "flight": {
            "id": a["id"], "airline": a["airline"], "airline_name": a["airline_short"],
            "flight_number": a["flight_number"],
            "origin": a["origin"], "origin_name": a["origin_name"],
            "destination": a["destination"], "destination_name": a["destination_name"],
            "date": a["date"], "day_of_week": DAYS[on.weekday()],
            "scheduled_departure": a["scheduled_departure_label"],
            "scheduled_arrival": a["scheduled_arrival_label"],
            "trip_of_day": a["leg_of_day"],
            # Kept away from the prediction: the small LLM confused the two percentages
            "route_usually_late_share": a["route_delay_rate"],
        },
        "prediction": {
            "delay_probability": a["delay_probability"],
            "risk_tier": a["risk_tier"],
            "threshold_definition": THRESHOLD_DEFINITION,
            "top_drivers": [{"label": d["label"], "impact": d["impact"]} for d in a["top_drivers"]],
        },
        "recommended_actions": actions_for(a["risk_tier"], role),
    }


# --- Tool 2: one airport or the whole network --------------------------------
def get_airport_summary(airport: str | None, on: date, role: str) -> dict:
    """Risk overview for departures from one airport, or the whole network if airport is None."""
    if err := _out_of_range("airport_summary", on):
        return err
    scope = airport.upper() if airport else "NETWORK"
    rows = service.filter_flights(on, origin=scope if airport else None)
    if not rows:
        return {"kind": "airport_summary", "found": False, "scope": scope, "date": on.isoformat(),
                "message": f"No departures from {scope} in the schedule.",
                "airports_with_departures": sorted({f["ORIGIN_AIRPORT"] for f in service.load_flights(on)})}

    counts = {t: sum(r["risk_tier"] == t for r in rows) for t in TIERS}

    # Average risk per time of day; precomputed so the small LLM never compares numbers
    blocks: dict[str, list[float]] = {"morning": [], "afternoon": [], "evening": [], "night": []}
    for r in rows:
        blocks[_time_of_day(r["scheduled_departure"])].append(r["delay_probability"])
    avg_by_time = {k: (round(sum(v) / len(v), 3) if v else None) for k, v in blocks.items()}
    riskiest_time = max((k for k, v in avg_by_time.items() if v is not None), key=lambda k: avg_by_time[k])

    riskiest = sorted(rows, key=lambda r: -r["delay_probability"])[:5]
    return {
        "kind": "airport_summary",
        "found": True,
        "scope": scope,
        "scope_name": AIRPORTS.get(scope, "All airports"),
        "date": on.isoformat(),
        "day_of_week": DAYS[on.weekday()],
        "total_flights": len(rows),
        "counts_by_tier": counts,
        "high_risk_share": round(counts["High"] / len(rows), 3),
        "avg_probability_by_time_of_day": avg_by_time,
        "riskiest_time_of_day": riskiest_time,
        "riskiest_flights": [{
            "flight": f"{r['airline']} {r['flight_number']}",
            "route": f"{r['origin']}→{r['destination']}",
            "scheduled_departure": r["scheduled_departure_label"],
            "delay_probability": r["delay_probability"],
            "risk_tier": r["risk_tier"],
            "top_driver": r["main_reason"],
        } for r in riskiest],
        # Fixed playbook for each tier that is present
        "recommended_actions": {t: actions_for(t, role) for t in TIERS if counts[t]},
    }
