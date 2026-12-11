"""Guardrailed delay assistant.

This rule-based version shows the guardrails the LLM agent must follow:
- it only uses the model's output for the flight (score, route history, reasons);
- it never predicts delay minutes or exact times;
- it never rebooks, changes schedules or makes promises.

To use an LLM, keep `guardrail()` as a pre-check, send the flight's alert payload as the
only context, and tell the model to answer from that context alone.
"""
from __future__ import annotations

import re
from datetime import date

from delay_ahead.api import aggregations as service
from delay_ahead.inference.explain import one_in

# Whole-word matches, so "eta" does not match "details" and "do" does not match "does"
REFUSE_MINUTES = re.compile(r"\b(minutes?|how late|exact time|what time|when will|eta|how long)\b")
REFUSE_ACTIONS = re.compile(r"\b(rebook\w*|book|booking|seats?|cancel\w*|refunds?|change the schedule|reschedul\w*|move the flight)\b")
ACTION_WORDS = re.compile(r"\b(first|do|actions?|next)\b")
DRAFT_WORDS = re.compile(r"\b(announce\w*|draft|notice|passengers?)\b")


def asks_for_draft(role: str, message: str) -> bool:
    return role == "gate" and bool(DRAFT_WORDS.search(message.lower()))


def guardrail(message: str) -> str | None:
    m = message.lower()
    if REFUSE_MINUTES.search(m):
        return "I can't predict exact minutes or times. The model only estimates the chance of arriving 15 or more minutes late."
    if REFUSE_ACTIONS.search(m):
        return "I can't make bookings or change schedules. Use the reservations or scheduling system. I can help you word a message."
    return None


def reply(role: str, message: str, on: date, flight_id: str | None) -> dict:
    blocked = guardrail(message)
    flight = service.get_flight(flight_id) if flight_id else None
    if blocked:
        if flight:
            p = service.summary_row(flight, on)["delay_probability"]
            blocked += f" For {flight['AIRLINE']} {flight['FLIGHT_NUMBER']}, about {one_in(p)} flights like it arrive that late."
        return {"reply": blocked, "refused": True, "draft": None}
    if not flight:
        return {"reply": "Open a flight first and I'll explain its score, or ask me about a specific flight.", "refused": False, "draft": None}

    a = service.alert(flight, on)
    name = f"{a['airline']} {a['flight_number']}"
    m = message.lower()
    if asks_for_draft(role, message):
        body = ("We expect an on-time departure." if a["risk_tier"] == "Low" else
                f"Busy traffic at {a['origin_name']} may delay our arrival. If your connection is less than 45 minutes "
                "after landing, please see an agent at the desk now so we can check your options.")
        draft = f"Good evening, passengers on {a['airline_short']} flight {a['flight_number']} to {a['destination_name']}. {body}"
        return {"reply": f"Here is a short announcement for {name}. It flags the risk without promising a delay.",
                "refused": False, "draft": draft}
    if ACTION_WORDS.search(m):
        steps = a["gate_actions"] if role == "gate" else a["planner_actions"]
        return {"reply": f"For a {a['risk_tier'].lower()}-risk flight, start with: " + "; ".join(s.lower() for s in steps) + ".",
                "refused": False, "draft": None}
    mine, route = one_in(a["delay_probability"]), one_in(a["route_delay_rate"])
    n, r = int(mine.split()[-1]), int(route.split()[-1])
    compare = "more often than" if n < r else "less often than" if n > r else "about the same as"
    # The route sentence already covers the route reason
    reasons = [d["label"] for d in a["top_drivers"] if d["feature"] != "ROUTE_RATE"][:2]
    return {
        "reply": (f"{name} from {a['origin_name']} to {a['destination_name']} leaves at {a['scheduled_departure_label']}. "
                  f"About {mine} flights like it arrive 15 or more minutes late ({a['risk_tier']} risk). That is {compare} usual: "
                  f"on this route, about {route} flights arrive late.\n\nMain reasons:\n" + "\n".join(f"- {r}" for r in reasons)),
        "refused": False, "draft": None,
    }
