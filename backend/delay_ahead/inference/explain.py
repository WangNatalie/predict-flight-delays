"""Make the top 3 SHAP drivers for a flight and convert them to plain-English reasons.

Input: SHAP contributions in probability points, grouped by feature group (keys below).
When the real model is wired in, group LightGBM `pred_contrib=True` columns into these
keys (or add new keys to COLUMNS and `reason()`).
"""
from __future__ import annotations

from datetime import date

from delay_ahead.api.reference import AIRPORTS, airline_name

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
SUFFIX = {1: "st", 2: "nd", 3: "rd"}

# Feature group -> dataset column(s) it comes from (shown under "How was this calculated?").
COLUMNS = {
    "DEP_HOUR": "SCHEDULED_DEPARTURE (hour)",
    "ORIGIN_VOLUME": "Departures that hour at ORIGIN_AIRPORT",
    "DEST_VOLUME": "Arrivals that hour at DESTINATION_AIRPORT",
    "LEG_OF_DAY": "Trip number, from TAIL_NUMBER",
    "ROUTE_RATE": "Route record, ORIGIN_AIRPORT + DESTINATION_AIRPORT",
    "AIRLINE": "AIRLINE",
    "DISTANCE": "DISTANCE",
    "MONTH": "MONTH",
    "DAY_OF_WEEK": "DAY_OF_WEEK",
}


def one_in(p: float) -> str:
    """Plain words instead of an exact percentage: 0.31 and 0.32 are both "1 in 3"."""
    return f"1 in {max(2, round(1 / max(p, 0.01)))}"


def ordinal(n: int) -> str:
    return f"{n}{SUFFIX.get(n, 'th')}"


def reason(feature: str, value: float, flight: dict, on: date, dep_hhmm: int | None = None, leg: int | None = None) -> str:
    """One plain-English sentence for one feature group's contribution."""
    dep = dep_hhmm if dep_hhmm is not None else flight["SCHEDULED_DEPARTURE"]
    hour = dep // 100
    leg = leg if leg is not None else flight["LEG_OF_DAY"]
    org, dst = flight["ORIGIN_AIRPORT"], flight["DESTINATION_AIRPORT"]
    if feature == "DEP_HOUR":
        if hour >= 17:
            return "Evening rush, when delays pile up"
        if hour >= 12:
            return "Afternoon, when delays start to build"
        if hour >= 9:
            return "Mid-morning departure"
        return "Early flight, before delays build up"
    if feature == "ORIGIN_VOLUME":
        return ("Busy hour at " if value >= 0 else "Quiet hour at ") + AIRPORTS.get(org, org)
    if feature == "DEST_VOLUME":
        return ("Lands at a busy time in " if value >= 0 else "Lands at a quiet time in ") + AIRPORTS.get(dst, dst)
    if feature == "LEG_OF_DAY":
        if leg >= 3:
            return f"The plane's {ordinal(leg)} trip today, so earlier delays carry over"
        if leg == 1:
            return "The plane's first trip today, so no delays to inherit"
        return "The plane's 2nd trip today"
    if feature == "ROUTE_RATE":
        rate = flight["ROUTE_DELAY_RATE"]
        if rate >= 0.28:
            return f"This route is often late (about {one_in(rate)} flights)"
        return f"Delays are common at {AIRPORTS.get(org, org)} or {AIRPORTS.get(dst, dst)}" if value > 0 else "This route is usually on time"
    if feature == "AIRLINE":
        name = airline_name(flight["AIRLINE"])
        if value > 0:
            return f"{name} runs late more often than average"
        if value < 0:
            return f"{name} has a strong on-time record"
        return f"{name}'s on-time record is average"
    if feature == "DISTANCE":
        # The group also holds scheduled time and schedule padding, so the words follow the real distance
        miles = flight["DISTANCE"]
        if miles < 600:
            return "Short flight, little time to make up a late start" if value >= 0 else "Short flight on a roomy schedule"
        if miles >= 1500:
            return "Long flight, with time to catch up in the air" if value < 0 else "Long flight on a tight schedule"
        return "Flight length and schedule add a little risk" if value >= 0 else "Flight length and schedule lower the risk a little"
    if feature == "MONTH":
        month = MONTHS[on.month - 1]
        if on.month == 12:
            return "December holiday travel"
        if value >= 0.025:
            return f"{month}, peak travel season"
        if value >= 0.015:
            return f"{month}, a busy travel month"
        if value <= 0.002:
            return f"{month}, a quieter travel month"
        return f"{month}, an average travel month"
    day = DAYS[on.weekday()]
    if value >= 0.02:
        return f"{day}, one of the busiest travel days"
    if value >= 0.005:
        return f"{day}, a busy travel day"
    if value <= -0.01:
        return f"{day}, a quiet travel day"
    return f"{day}, an average travel day"


def drivers(contributions: dict[str, float], flight: dict, on: date, dep_hhmm: int | None = None, leg: int | None = None) -> list[dict]:
    """All contributions as reason objects, largest effect first."""
    items = [
        {"feature": k, "column": COLUMNS.get(k, k), "impact": v, "label": reason(k, v, flight, on, dep_hhmm, leg)}
        for k, v in contributions.items()
    ]
    return sorted(items, key=lambda d: abs(d["impact"]), reverse=True)


def top_drivers(all_drivers: list[dict], tier: str, n: int = 3) -> list[dict]:
    """Top reasons: what pushes risk up for Medium/High, what keeps it down for Low."""
    up = [d for d in all_drivers if d["impact"] > 0]
    down = [d for d in all_drivers if d["impact"] < 0]
    zero = [d for d in all_drivers if d["impact"] == 0]
    return ((down + up) if tier == "Low" else (up + down))[:n] + zero[:max(0, n - len(up) - len(down))]
