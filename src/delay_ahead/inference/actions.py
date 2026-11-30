"""Rule-based action playbook: map a risk tier to planner and gate agent actions (PRD section 3).

Tiers use the calibrated limits in `risk_bands` of the model config
(Low < medium ≤ Medium < high ≤ High).
"""
from __future__ import annotations

from functools import lru_cache

from delay_ahead.config import ROOT, load_config

TIERS = ("Low", "Medium", "High")

PLANNER_ACTIONS = {
    "High": ["Assign a backup crew", "Add extra turnaround time", "Have a spare plane ready"],
    "Medium": ["Keep an eye on turnaround time", "Let the standby crew know"],
    "Low": ["No action needed"],
}

GATE_ACTIONS = {
    "High": [
        "Warn passengers with connections under 45 min",
        "Offer early rebooking",
        "Coordinate a gate hold if needed",
        "Check the incoming plane is on time",
    ],
    "Medium": ["Find passengers with connections under 45 min", "Have a standby announcement ready"],
    "Low": ["Board as normal"],
}


@lru_cache
def risk_bands() -> dict[str, float]:
    """Tier limits from the shipped model (models/final/config.yaml), else configs/default.yaml."""
    final = ROOT / "models" / "final" / "config.yaml"
    cfg = load_config(final) if final.exists() else load_config()
    bands = cfg["risk_bands"]
    return {"medium": float(bands["medium"]), "high": float(bands["high"])}


def risk_tier(probability: float) -> str:
    bands = risk_bands()
    if probability >= bands["high"]:
        return "High"
    if probability >= bands["medium"]:
        return "Medium"
    return "Low"


def planner_actions(tier: str) -> list[str]:
    return PLANNER_ACTIONS[tier]


def gate_actions(tier: str) -> list[str]:
    return GATE_ACTIONS[tier]
