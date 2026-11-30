"""Request and response models for the API (see the sample /predict response in the PRD)."""
from __future__ import annotations

import datetime as dt
from typing import Literal, Optional

from pydantic import BaseModel, Field

from delay_ahead.api.scoring import REPLAY_DATE

Tier = Literal["Low", "Medium", "High"]


class PredictRequest(BaseModel):
    flight_id: str = Field(..., examples=["AA1482"])
    date: dt.date = Field(REPLAY_DATE, examples=[REPLAY_DATE.isoformat()])
    scheduled_departure: Optional[int] = Field(None, ge=0, le=2359, description="HHMM, as in flights.csv", examples=[800])
    leg_of_day: Optional[int] = Field(None, ge=1, le=8, examples=[2])


class AssistantRequest(BaseModel):
    role: Literal["planner", "gate"] = "planner"
    message: str = Field(..., min_length=1, max_length=500)
    flight_id: Optional[str] = None
    date: dt.date = REPLAY_DATE


class AssistantReply(BaseModel):
    reply: str
    refused: bool
    draft: Optional[str] = None
