"""Request and response models for the API."""
from __future__ import annotations

import datetime as dt
from typing import Literal, Optional

from pydantic import BaseModel, Field

from delay_ahead.api.scoring import REPLAY_DATE

Tier = Literal["Low", "Medium", "High"]


class PredictRequest(BaseModel):
    flight_id: str = Field(..., examples=["AA1482"])
    date: Optional[dt.date] = Field(None, description="The flight's day; only used for sample flights, which have no date")
    shift_minutes: int = Field(0, ge=-720, le=720, description="Move the departure this many minutes; can cross midnight", examples=[90])
    leg_of_day: Optional[int] = Field(None, ge=1, le=8, examples=[2])


class AssistantRequest(BaseModel):
    role: Literal["planner", "gate"] = "planner"
    message: str = Field(..., min_length=1, max_length=500)
    flight_id: Optional[str] = None
    date: dt.date = REPLAY_DATE
    gate_origin: Optional[str] = Field(None, max_length=3, description="Gate agent's airport; default from config")
    session_id: str = Field("default", max_length=64, description="One chat; the AI agent keeps its memory per session")


class AssistantReply(BaseModel):
    reply: str
    refused: bool
    draft: Optional[str] = None
    source: Literal["ai", "rules"] = "rules"
    fallback_reason: Optional[str] = Field(None, description="Set when the AI could not answer and the rules did")
