"""Prompts for the chatbot agent. Kept short and literal for a 3B-parameter model."""
from __future__ import annotations

import json
from datetime import date, timedelta

from delay_ahead.inference.explain import one_in

# --- Step 1: Route ------------------------------------------------------------
ROUTER_SYSTEM = """You classify messages for a flight delay assistant.
Return ONLY a JSON object with these keys:
  "intent": "flight_risk" (one specific flight), "airport_summary" (an airport or the whole network), or "general" (anything else)
  "airline": 2-character airline code or null
  "flight_number": digits only, as a string, or null
  "airport": 3-letter airport code or null
  "date_text": the date words exactly as the user wrote them (e.g. "tomorrow", "Friday", "Dec 18"), or null
Airline codes: American=AA, Alaska=AS, JetBlue=B6, Delta=DL, Atlantic Southeast=EV, Frontier=F9, Hawaiian=HA,
American Eagle=MQ, Spirit=NK, SkyWest=OO, United=UA, US Airways=US, Virgin America=VX, Southwest=WN.
Never guess values that are not in the message."""

_FEW_SHOT = [
    ("Is AA 1482 going to be late?",
     {"intent": "flight_risk", "airline": "AA", "flight_number": "1482", "airport": None, "date_text": None}),
    ("delta 2210 on Dec 18",
     {"intent": "flight_risk", "airline": "DL", "flight_number": "2210", "airport": None, "date_text": "Dec 18"}),
    ("How does ORD look tomorrow?",
     {"intent": "airport_summary", "airline": None, "flight_number": None, "airport": "ORD", "date_text": "tomorrow"}),
    ("Which flights are riskiest across the network on Friday?",
     {"intent": "airport_summary", "airline": None, "flight_number": None, "airport": None, "date_text": "Friday"}),
    ("What about tomorrow?",
     {"intent": "general", "airline": None, "flight_number": None, "airport": None, "date_text": "tomorrow"}),
    ("Why?",
     {"intent": "general", "airline": None, "flight_number": None, "airport": None, "date_text": None}),
    ("Hi, what can you do?",
     {"intent": "general", "airline": None, "flight_number": None, "airport": None, "date_text": None}),
]


def router_messages(message: str) -> list[dict]:
    """System prompt + few-shot pairs + the new message."""
    msgs = [{"role": "system", "content": ROUTER_SYSTEM}]
    for user, answer in _FEW_SHOT:
        msgs += [{"role": "user", "content": user},
                 {"role": "assistant", "content": json.dumps(answer)}]
    msgs.append({"role": "user", "content": message})
    return msgs


# --- Step 3: Respond ----------------------------------------------------------
RESPONDER_BASE = """You are Delay Ahead, an assistant that estimates the chance that a U.S. domestic flight arrives 15 or more minutes late.
Rules:
- Use ONLY facts from the TOOL RESULT message. Never invent flights, times, percentages or reasons.
- Copy numbers from the result; never calculate new numbers.
- Never predict delay minutes or exact times, and never promise anything.
- Do not give advice or suggest actions.
- If "found" is false, reply in at most 2 sentences: repeat the "message", then list up to 3 of the
  suggested flights or airports from the result. Nothing else.
- Do not mention "TOOL RESULT" or JSON. Plain text only, no tables, no markdown headings."""

# Style per role, and per kind of tool result (one flight vs. an airport/network summary)
ROLE_STYLE = {
    "gate": {
        "flight_risk": """The user is a GATE AGENT at a busy gate podium; keep it glanceable. Reply in at most 4 short lines:
Line 1: answer the question in one sentence with the flight and risk tier.
The agent already sees the tier and the reasons on screen, so add what the screen does not make obvious:
the incoming flight from this_plane_today, passengers_connecting_under_45_min, and whether a delay spreads (delay_spreads_to).
Do not list the reasons or the actions.""",
        "airport_summary": """The user is a GATE AGENT at a busy gate podium; keep it glanceable. Reply in at most 4 short lines:
Line 1: the airport (or network), day and the counts per tier.
Next lines: the first 3 of flights_to_handle_first, one per line, with route, departure time, risk tier and delay_spreads_to.""",
    },
    "planner": {
        "flight_risk": """The user is an OPERATIONS PLANNER at a desk. Reply in up to 6 lines:
answer the question first. The planner already sees the tier and the reasons on screen, so focus on what helps decide:
how urgent it is (priority_today: rank N of M today), how far a delay spreads (delay_spreads_to, this_plane_today: later flights
and the turnaround before the next one), and whether a nearby departure time is safer (best_nearby_departure).
Mention the reasons in at most one short line. Do not list the actions.""",
        "airport_summary": """The user is an OPERATIONS PLANNER at a desk. Reply in up to 10 lines:
1. Total flights, the counts per tier and the high-risk share.
2. The riskiest time of day (riskiest_time_of_day) and how many flights then are late (e.g. "about 1 in 3").
3. The flights to handle first (flights_to_handle_first), one per line: flight, route, departure time, risk tier and delay_spreads_to.
Say they are ordered by risk and by how many later flights a delay would spread to.""",
    },
}
GENERAL_STYLE = {
    "gate": "The user is a GATE AGENT at a busy gate podium; keep it glanceable. Reply in at most 3 short lines.",
    "planner": "The user is an OPERATIONS PLANNER at a desk. Reply in a few clear sentences.",
}

NO_TOOL_NOTE = """No tool was run for this message, so you have NO flight data.
Do not mention any flight, percentage or airport status. Briefly say what you can do: check one flight
(e.g. "AA 1482 tomorrow") or summarise an airport or the whole network (e.g. "How does ORD look on Friday?")."""

EXPLAIN_NOTE = """The user is asking WHY. Explain the prediction in the TOOL RESULT using its top_drivers
(or each flight's top_driver in flights_to_handle_first), in plain English."""


def responder_system(role: str, kind: str | None, today: date) -> str:
    """kind is the tool result's "kind", or None when no tool ran."""
    style = ROLE_STYLE[role].get(kind) if kind else None
    # Tell the model the demo date, so "tomorrow" and a 2015 date in the result agree
    when = (f"In this demo, today is {today:%A %Y-%m-%d} and tomorrow is "
            f"{today + timedelta(days=1):%A %Y-%m-%d}. The dates in the result are correct.")
    return f"{RESPONDER_BASE}\n{when}\n\n{style or GENERAL_STYLE[role]}"


_PERCENT_KEYS = ("probability", "rate", "share")


def _for_llm(obj, key: str = ""):
    """Prepare a tool result for the LLM so it never has to convert or compare numbers:
    0.34 -> "about 1 in 3" for probability/rate fields, 0.508 -> "51%" for share fields, and driver impacts are dropped
    (they only set the order of the reasons)."""
    is_pct = any(w in key for w in _PERCENT_KEYS)
    if isinstance(obj, dict):
        # Children of a percent field (e.g. the time-of-day averages) inherit its key
        return {k: _for_llm(v, key if is_pct else k) for k, v in obj.items() if k != "impact"}
    if isinstance(obj, list):
        return [_for_llm(v, key) for v in obj]
    if isinstance(obj, float) and is_pct:
        return f"{obj:.0%}" if "share" in key and "late" not in key else f"about {one_in(obj)}"
    return obj


def tool_result_message(data: dict) -> dict:
    text = json.dumps(_for_llm(data), ensure_ascii=False)
    return {"role": "system", "content": "TOOL RESULT (JSON):\n" + text}
