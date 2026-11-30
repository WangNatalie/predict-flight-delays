"""Tests run on the 66 sample flights, so they do not need the data files."""
import os

import pytest

os.environ["DELAY_AHEAD_SAMPLE"] = "1"


@pytest.fixture(autouse=True)
def no_api_key(monkeypatch):
    # A real key from .env would send test chats to Groq; tests that need a key set their own
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
