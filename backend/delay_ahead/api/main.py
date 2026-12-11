"""FastAPI app (/api/v1): POST /predict, GET /dashboard/summary, GET /flights, GET /flights/{flight_id}/alert,
plus GET /meta and POST /assistant for the web app. Allows CORS from the Next.js frontend.

Run from the repo root:  uvicorn delay_ahead.api.main:app --reload --port 8000   (docs at /docs)
"""
from __future__ import annotations

import logging
import os
from datetime import date, datetime
from typing import Literal, Optional

from fastapi import Body, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from delay_ahead.agent import DelayAheadAgent
from delay_ahead.agent.agent import api_key as agent_api_key
from delay_ahead.agent.agent import status as agent_status
from delay_ahead.api import aggregations, assistant
from delay_ahead.api.reference import AIRPORTS, GATE_SCOPE, REPLAY_TIME, THRESHOLD_DEFINITION, airline_name
from delay_ahead.api.schemas import AssistantReply, AssistantRequest, PredictRequest, Tier
from delay_ahead.api.scoring import REPLAY_DATE, scorer
from delay_ahead.inference.actions import risk_bands

app = FastAPI(title="Delay Ahead API", version="0.1.0",
              description="Flight delay risk from schedule data, with a model trained on 2015 DOT flights.")
# Deployed web app addresses come from CORS_ORIGINS (comma-separated)
origins = ["http://localhost:3000", "http://127.0.0.1:3000"] + [o.strip() for o in os.environ.get("CORS_ORIGINS", "").split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins,
                   allow_methods=["*"], allow_headers=["*"])


def in_range(d: date) -> date:
    if not scorer.valid(d):
        dates = scorer.dates()
        raise HTTPException(422, f"No flights on {d}. " + (f"Pick a date from {dates[0]} to {dates[-1]}." if dates else "Pick a date in 2015."))
    return d


def flight_or_404(flight_id: str) -> dict:
    f = aggregations.get_flight(flight_id)
    if not f:
        raise HTTPException(404, f"Unknown flight {flight_id}")
    return f


@app.get("/api/v1/health")
def health() -> dict:
    return {"status": "ok", "flights": len(aggregations.load_flights()), "scorer": type(scorer).__name__,
            "assistant": agent_status()}


@app.get("/api/v1/meta")
def meta() -> dict:
    flights = aggregations.load_flights()
    used = {f["ORIGIN_AIRPORT"] for f in flights} | {f["DESTINATION_AIRPORT"] for f in flights}
    airlines = {f["AIRLINE"] for f in flights}
    return {
        "airlines": [{"code": k, "name": airline_name(k)} for k in sorted(airlines, key=airline_name)],
        "dates": scorer.dates(),
        "airports": [{"code": k, "name": AIRPORTS[k]} for k in sorted(used, key=lambda k: AIRPORTS[k])],
        "thresholds": risk_bands(), "threshold_definition": THRESHOLD_DEFINITION,
        "replay": {"date": REPLAY_DATE.isoformat(), "time": REPLAY_TIME},
        "gate_scope": GATE_SCOPE,
        "flights": [{"id": f["id"], "airline": f["AIRLINE"],
                     "label": f"{f['AIRLINE']} {f['FLIGHT_NUMBER']} · {f['ORIGIN_AIRPORT']} → {f['DESTINATION_AIRPORT']} · "
                              f"{aggregations.hhmm_label(f['SCHEDULED_DEPARTURE'])}"}
                    for f in sorted(flights, key=lambda f: (f["AIRLINE"], f["SCHEDULED_DEPARTURE"]))],
    }


@app.get("/api/v1/dashboard/summary")
def dashboard_summary(date_: date = Query(REPLAY_DATE, alias="date"), airline: Optional[str] = None,
                      airport: Optional[str] = None, origin: Optional[str] = None,
                      hour: Optional[int] = Query(None, ge=0, le=23)) -> dict:
    """KPI strip, tier counts, riskiest hour and the airport-by-hour heatmap."""
    return aggregations.dashboard_summary(in_range(date_), airline, airport, hour, origin)


@app.get("/api/v1/flights")
def flights(date_: date = Query(REPLAY_DATE, alias="date"), airline: Optional[str] = None, airport: Optional[str] = None,
            origin: Optional[str] = None, hour: Optional[int] = Query(None, ge=0, le=23),
            dep_from: Optional[int] = None, dep_to: Optional[int] = None, risk_tier: Optional[Tier] = None,
            q: Optional[str] = None, flagged: bool = False, sort: Literal["priority", "probability", "departure", "flight"] = "probability",
            order: Literal["asc", "desc"] = "desc", limit: int = Query(200, ge=1, le=1000), offset: int = Query(0, ge=0)) -> dict:
    """Scored flights for the planner table and the gate agent watchlist."""
    rows = aggregations.filter_flights(in_range(date_), airline, airport, origin, hour, dep_from, dep_to, risk_tier, q)
    if flagged:
        rows = [r for r in rows if r["id"] in _flags]
    rows.sort(key=aggregations.SORT_KEYS[sort], reverse=order == "desc")
    return {"total": len(rows), "items": rows[offset:offset + limit]}


@app.get("/api/v1/flights/{flight_id}/alert")
def flight_alert(flight_id: str, date_: date = Query(REPLAY_DATE, alias="date")) -> dict:
    """One flight: risk, top 3 plain-English drivers, every contribution, and both playbooks."""
    return {**aggregations.alert(flight_or_404(flight_id), in_range(date_)),
            "done_actions": list(_done.get(("gate", flight_id), {}).values()),
            "planner_done_actions": list(_done.get(("planner", flight_id), {}).values()),
            "flagged": flight_id in _flags}


# Checklist ticks per (role, flight), so nobody repeats an action and a pilot can count actions.
# Flags mark flights a planner wants to follow up. Both are kept in memory: they are lost when the API restarts.
_done: dict[tuple[str, str], dict[int, dict]] = {}
_flags: dict[str, str] = {}


@app.put("/api/v1/flights/{flight_id}/flag")
def set_flag(flight_id: str, flagged: bool = Body(embed=True)) -> dict:
    flight_or_404(flight_id)
    if flagged:
        _flags.setdefault(flight_id, datetime.now().isoformat(timespec="seconds"))
    else:
        _flags.pop(flight_id, None)
    return {"flagged": flagged}


@app.put("/api/v1/flights/{flight_id}/actions/{index}")
def set_action(flight_id: str, index: int, done: bool = Body(embed=True), role: Literal["gate", "planner"] = "gate") -> dict:
    f = flight_or_404(flight_id)
    actions = aggregations.alert(f, f.get("DATE", REPLAY_DATE))[f"{role}_actions"]
    if not 0 <= index < len(actions):
        raise HTTPException(422, f"Action index must be 0 to {len(actions) - 1}")
    ticks = _done.setdefault((role, flight_id), {})
    if done:
        ticks.setdefault(index, {"index": index, "action": actions[index], "at": datetime.now().isoformat(timespec="seconds")})
    else:
        ticks.pop(index, None)
    return {"done_actions": list(ticks.values())}


@app.get("/api/v1/actions")
def action_log() -> list[dict]:
    """Every saved checklist tick, for a pilot to compare flagged flights that got action with ones that did not."""
    return [{"role": role, "flight_id": fid, **t} for (role, fid), ticks in _done.items() for t in ticks.values()]


@app.post("/api/v1/predict")
def predict(req: PredictRequest) -> dict:
    """What-if simulator: re-score a flight at a new departure time (up to 12 h either way) or trip number."""
    return aggregations.predict(flight_or_404(req.flight_id), req.shift_minutes, req.leg_of_day, in_range(req.date) if req.date else None)


log = logging.getLogger("delay_ahead.assistant")
_agents: dict[str, DelayAheadAgent] = {}


@app.post("/api/v1/assistant", response_model=AssistantReply)
def ask(req: AssistantRequest) -> dict:
    """AI assistant (LLM agent on Groq). Gate announcement drafts, a missing API key and an unreachable API use the rule-based assistant."""
    on = in_range(req.date)
    if assistant.asks_for_draft(req.role, req.message):
        return assistant.reply(req.role, req.message, on, req.flight_id)
    if not agent_api_key():
        return rules_fallback(req, on, "No API key is set", "GROQ_API_KEY is not set")
    if req.session_id not in _agents:
        if len(_agents) >= 200:
            _agents.pop(next(iter(_agents)))
        _agents[req.session_id] = DelayAheadAgent(req.role)
    agent = _agents[req.session_id]
    agent.set_role(req.role)
    agent.gate_origin = req.gate_origin
    agent.focus(req.flight_id, on)
    out = agent.chat(req.message)
    if out["offline"]:
        return rules_fallback(req, on, "The AI model did not answer", out["error"])
    return {"reply": out["reply"], "refused": out["refused"], "draft": None, "source": "ai"}


def rules_fallback(req: AssistantRequest, on: date, reason: str, detail: str) -> dict:
    """Rule-based reply when the LLM cannot answer. Logged and labeled, so a broken key or model is not hidden."""
    log.warning("Assistant fell back to rule-based replies: %s", detail)
    return {**assistant.reply(req.role, req.message, on, req.flight_id), "fallback_reason": reason}
