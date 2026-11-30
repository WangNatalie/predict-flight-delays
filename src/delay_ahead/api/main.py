"""FastAPI app (/api/v1): POST /predict, GET /dashboard/summary, GET /flights, GET /flights/{flight_id}/alert,
plus GET /meta and POST /assistant for the web app. Allows CORS from the Next.js frontend.

Run from the repo root:  uvicorn delay_ahead.api.main:app --reload --port 8000   (docs at /docs)
"""
from __future__ import annotations

from datetime import date
from typing import Literal, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from delay_ahead.api import aggregations, assistant
from delay_ahead.api.reference import AIRLINES, AIRPORTS, GATE_SCOPE, REPLAY_DATE, REPLAY_TIME, THRESHOLD_DEFINITION
from delay_ahead.api.schemas import AssistantReply, AssistantRequest, PredictRequest, Tier
from delay_ahead.api.scoring import scorer
from delay_ahead.inference.actions import risk_bands

app = FastAPI(title="Delay Ahead API", version="0.1.0",
              description="Flight delay risk from 2015 DOT schedule data. Serves sample flights until batch scoring is wired in.")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
                   allow_methods=["*"], allow_headers=["*"])


def in_2015(d: date) -> date:
    if d.year != 2015:
        raise HTTPException(422, "The dataset only covers 2015.")
    return d


def flight_or_404(flight_id: str) -> dict:
    f = aggregations.get_flight(flight_id)
    if not f:
        raise HTTPException(404, f"Unknown flight {flight_id}")
    return f


@app.get("/api/v1/health")
def health() -> dict:
    return {"status": "ok", "flights": len(aggregations.load_flights()), "scorer": type(scorer).__name__}


@app.get("/api/v1/meta")
def meta() -> dict:
    flights = aggregations.load_flights()
    used = {f["ORIGIN_AIRPORT"] for f in flights} | {f["DESTINATION_AIRPORT"] for f in flights}
    return {
        "airlines": [{"code": k, "name": v[0], "short": v[1]} for k, v in sorted(AIRLINES.items(), key=lambda kv: kv[1][1])],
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
    return aggregations.dashboard_summary(in_2015(date_), airline, airport, hour, origin)


@app.get("/api/v1/flights")
def flights(date_: date = Query(REPLAY_DATE, alias="date"), airline: Optional[str] = None, airport: Optional[str] = None,
            origin: Optional[str] = None, hour: Optional[int] = Query(None, ge=0, le=23),
            dep_from: Optional[int] = None, dep_to: Optional[int] = None, risk_tier: Optional[Tier] = None,
            q: Optional[str] = None, sort: Literal["probability", "departure", "flight"] = "probability",
            order: Literal["asc", "desc"] = "desc", limit: int = Query(200, ge=1, le=1000), offset: int = Query(0, ge=0)) -> dict:
    """Scored flights for the planner table and the gate agent watchlist."""
    rows = aggregations.filter_flights(in_2015(date_), airline, airport, origin, hour, dep_from, dep_to, risk_tier, q)
    rows.sort(key=aggregations.SORT_KEYS[sort], reverse=order == "desc")
    return {"total": len(rows), "items": rows[offset:offset + limit]}


@app.get("/api/v1/flights/{flight_id}/alert")
def flight_alert(flight_id: str, date_: date = Query(REPLAY_DATE, alias="date")) -> dict:
    """One flight: risk, top 3 plain-English drivers, every contribution, and both playbooks."""
    return aggregations.alert(flight_or_404(flight_id), in_2015(date_))


@app.post("/api/v1/predict")
def predict(req: PredictRequest) -> dict:
    """What-if simulator: re-score a flight with a new date, departure time or trip number."""
    if req.scheduled_departure is not None and req.scheduled_departure % 100 >= 60:
        raise HTTPException(422, "scheduled_departure must be HHMM")
    return aggregations.predict(flight_or_404(req.flight_id), in_2015(req.date), req.scheduled_departure, req.leg_of_day)


@app.post("/api/v1/assistant", response_model=AssistantReply)
def ask(req: AssistantRequest) -> dict:
    """Guardrailed assistant: answers only from the model output for one flight."""
    return assistant.reply(req.role, req.message, in_2015(req.date), req.flight_id)
