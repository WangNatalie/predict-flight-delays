"""Load settings from configs/*.yaml."""

from pathlib import Path

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
# Secrets such as GROQ_API_KEY; variables already set in the shell take priority
load_dotenv(ROOT / ".env")


def load_config(path: Path = ROOT / "configs" / "default.yaml") -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


def data_path(cfg: dict, key: str) -> Path:
    return ROOT / cfg["data"][key]


def agent_config(cfg: dict | None = None) -> dict:
    """Settings for the chatbot agent (LLM API, temperatures, roles)."""
    return (cfg or load_config())["agent"]
