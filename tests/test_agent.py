"""Tests for the chatbot agent. A fake LLM client is used, so Ollama is not needed."""
import json
from datetime import date
from types import SimpleNamespace

import pytest
from openai import OpenAI

from delay_ahead.agent import DelayAheadAgent
from delay_ahead.agent.agent import parse_date_text, regex_route
from delay_ahead.agent.prompts import tool_result_message
from delay_ahead.agent.tools import get_airport_summary, get_flight_risk
from delay_ahead.api import aggregations
from delay_ahead.api.reference import REPLAY_DATE

TODAY = REPLAY_DATE  # Thursday 2015-12-17


class FakeClient:
    """Mimics client.chat.completions.create(). Router calls get `route`; others get `reply`."""

    def __init__(self, route: dict | None = None, reply: str = "OK"):
        self.route, self.reply = route or {}, reply
        self.calls: list[dict] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        content = json.dumps(self.route) if "response_format" in kwargs else self.reply
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


# --- Regex router and dates ---------------------------------------------------
@pytest.mark.parametrize("text,airline,number", [
    ("Is AA 1482 late?", "AA", "1482"), ("aa1482 tomorrow", "AA", "1482"),
    ("Delta flight 2210?", "DL", "2210"), ("American Eagle 3304", "MQ", "3304"), ("B6-1018", "B6", "1018"),
])
def test_regex_flight(text, airline, number):
    r = regex_route(text)
    assert (r["airline"], r["flight_number"]) == (airline, number)


def test_regex_airport():
    assert regex_route("How does ORD look?")["airport"] == "ORD"
    assert regex_route("how is chicago doing")["airport"] == "ORD"
    assert regex_route("flights out of laguardia")["airport"] == "LGA"
    assert regex_route("the sea is calm")["airport"] is None


@pytest.mark.parametrize("text,expected", [
    ("tomorrow", date(2015, 12, 18)), ("Saturday", date(2015, 12, 19)), ("next thursday", date(2015, 12, 24)),
    ("Dec 24", date(2015, 12, 24)), ("Jan 5", date(2015, 1, 5)), ("12/24", date(2015, 12, 24)),
    ("2016-01-01", date(2016, 1, 1)), ("hello", None),
])
def test_parse_date(text, expected):
    assert parse_date_text(text, TODAY) == expected


# --- Tools: same numbers as the web app -----------------------------------------
def test_flight_tool_matches_alert_endpoint():
    out = get_flight_risk("AA", "1482", TODAY, "gate")
    a = aggregations.alert(aggregations.get_flight("AA1482"), TODAY)
    assert out["prediction"]["delay_probability"] == a["delay_probability"]
    assert out["prediction"]["risk_tier"] == a["risk_tier"]
    assert out["recommended_actions"] == a["gate_actions"]
    assert get_flight_risk("AA", "1482", TODAY, "planner")["recommended_actions"] == a["planner_actions"]


def test_flight_tool_not_found_and_other_years():
    assert get_flight_risk("ZZ", "1", TODAY, "gate")["suggested_flights"]
    assert "2015" in get_flight_risk("AA", "1482", date(2016, 1, 1), "gate")["message"]


def test_summary_tool():
    out = get_airport_summary(None, TODAY, "planner")
    assert out["total_flights"] == len(aggregations.load_flights())
    assert sum(out["counts_by_tier"].values()) == out["total_flights"]
    probs = [f["delay_probability"] for f in out["riskiest_flights"]]
    assert len(probs) == 5 and probs == sorted(probs, reverse=True)
    assert get_airport_summary("ORD", TODAY, "gate")["scope"] == "ORD"
    assert get_airport_summary("XYZ", TODAY, "gate")["found"] is False


def test_llm_sees_percentages_not_raw_numbers():
    data = get_airport_summary(None, TODAY, "planner")
    text = tool_result_message(data)["content"]
    assert '"impact"' not in text and "0." not in text.split("riskiest_flights")[0]


# --- Agent ------------------------------------------------------------------------
def test_flight_question_and_followups():
    client = FakeClient({"intent": "flight_risk", "airline": "AA", "flight_number": "1482"})
    agent = DelayAheadAgent("gate", client=client, today=TODAY)

    out = agent.chat("Is AA 1482 late?")
    assert out["intent"] == "flight_risk" and out["data"]["flight"]["date"] == "2015-12-17"
    for action in out["data"]["recommended_actions"]:  # Fixed actions are appended by code
        assert action in out["reply"]

    client.route = {"intent": "general", "date_text": "tomorrow"}
    out = agent.chat("What about tomorrow?")
    assert out["intent"] == "flight_risk" and out["data"]["flight"]["date"] == "2015-12-18"

    client.route = {"intent": "general"}
    out = agent.chat("Why?")
    assert out["data"]["flight"]["date"] == "2015-12-18"
    assert "Actions:" not in out["reply"]


def test_guardrail_refuses_before_the_llm():
    client = FakeClient()
    out = DelayAheadAgent("gate", client=client, today=TODAY).chat("How many minutes late will AA 1482 be?")
    assert out["refused"] is True and client.calls == []


def test_ignores_copied_few_shot_values():
    # The model copies "AA 1482" from the examples although the message has no flight
    client = FakeClient({"intent": "flight_risk", "airline": "AA", "flight_number": "1482"})
    out = DelayAheadAgent(client=client, today=TODAY).chat("is my flight late?")
    assert out["data"]["found"] is False


@pytest.mark.parametrize("route", [{"intent": "flight_risk"}, {"intent": "general"}])
def test_unknown_airline_code(route):
    agent = DelayAheadAgent("gate", client=FakeClient(route), today=TODAY)
    agent.chat("Is AA 1482 late?")  # A remembered flight must not be reused for ZZ 9
    out = agent.chat("Is ZZ 9 late?")
    assert out["intent"] == "flight_risk" and out["data"]["found"] is False
    assert "ZZ is not an airline code" in out["data"]["message"]
    assert regex_route("Is it late on 18 Dec?")["unknown_airline"] is None


def test_airport_summary_role_actions():
    client = FakeClient({"intent": "airport_summary", "airport": "ORD"})
    out = DelayAheadAgent("planner", client=client, today=TODAY).chat("How does ORD look?")
    assert out["intent"] == "airport_summary" and out["data"]["scope"] == "ORD"
    assert "Actions for" in out["reply"]


def test_offline_ollama():
    # A real client pointed at a closed port behaves like a stopped Ollama
    dead = OpenAI(base_url="http://127.0.0.1:9/v1", api_key="x", max_retries=0, timeout=2)
    out = DelayAheadAgent(client=dead, today=TODAY).chat("Is AA 1482 late?")
    assert "Ollama" in out["reply"]
    assert out["data"]["found"] is True  # The regex router still finds the flight


def test_history_is_trimmed_and_reset():
    agent = DelayAheadAgent(client=FakeClient(), today=TODAY)
    for _ in range(10):
        agent.chat("hello")
    assert len(agent.history) == agent.cfg["max_history_messages"]
    agent.reset()
    assert agent.history == [] and agent.last_query is None


def test_bad_role():
    with pytest.raises(ValueError):
        DelayAheadAgent("pilot", client=FakeClient())
