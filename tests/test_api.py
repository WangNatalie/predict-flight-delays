"""API tests for the web app endpoints (runs on the sample scorer)."""
from fastapi.testclient import TestClient

from delay_ahead.api.main import app
from delay_ahead.inference.actions import risk_bands

client = TestClient(app)


def test_meta_has_all_14_airlines_and_model_bands():
    r = client.get("/api/v1/meta").json()
    assert len(r["airlines"]) == 14
    assert r["thresholds"] == risk_bands()


def test_alert_contributions_add_up():
    a = client.get("/api/v1/flights/AA1482/alert", params={"date": "2015-12-17"}).json()
    assert a["risk_tier"] == "High"
    assert len(a["top_drivers"]) == 3
    assert abs(a["base_rate"] + sum(c["impact"] for c in a["contributions"]) - a["delay_probability"]) < 0.01


def test_saturday_is_calmer():
    thu = client.get("/api/v1/flights/AA1482/alert", params={"date": "2015-12-17"}).json()
    sat = client.get("/api/v1/flights/AA1482/alert", params={"date": "2015-12-19"}).json()
    assert sat["delay_probability"] < thu["delay_probability"]


def test_tier_shares_look_like_the_real_model():
    s = client.get("/api/v1/dashboard/summary", params={"date": "2015-12-17"}).json()
    assert s["total_flights"] == 66 and s["airlines_count"] == 14
    assert 0.05 <= s["high_risk_share"] <= 0.15  # real model: High is the top ~10%
    assert len(s["heatmap"]["rows"]) == 8 and len(s["heatmap"]["hours"]) == 19


def test_flights_filters_and_sort():
    r = client.get("/api/v1/flights", params={"risk_tier": "High", "sort": "probability", "order": "desc"}).json()
    probs = [f["delay_probability"] for f in r["items"]]
    assert probs == sorted(probs, reverse=True) and all(p >= risk_bands()["high"] for p in probs)
    gate = client.get("/api/v1/flights", params={"airline": "AA", "origin": "ORD", "dep_from": 1640, "dep_to": 2040}).json()
    assert gate["total"] == 6


def test_predict_morning_is_lower():
    dep = client.get("/api/v1/flights/AA1482/alert").json()["scheduled_departure"]
    shift = 8 * 60 - ((dep // 100) * 60 + dep % 100)
    r = client.post("/api/v1/predict", json={"flight_id": "AA1482", "shift_minutes": shift}).json()
    assert r["prediction"]["delay_probability"] < r["scheduled"]["delay_probability"]
    assert r["model_input"]["SCHEDULED_DEPARTURE"] == 800
    assert len(r["hourly_curve"]) == 24


def test_predict_can_cross_midnight_but_not_past_12_hours():
    dep = client.get("/api/v1/flights/AA1482/alert").json()["scheduled_departure"]
    to_1am = 24 * 60 + 60 - ((dep // 100) * 60 + dep % 100)
    r = client.post("/api/v1/predict", json={"flight_id": "AA1482", "shift_minutes": to_1am}).json()
    assert r["model_input"]["SCHEDULED_DEPARTURE"] == 100 and r["prediction"]["date"] > r["scheduled"]["date"]
    assert client.post("/api/v1/predict", json={"flight_id": "AA1482", "shift_minutes": 721}).status_code == 422
    assert client.post("/api/v1/predict", json={"flight_id": "XX1"}).status_code == 404


def test_assistant_guardrails():
    r = client.post("/api/v1/assistant", json={"role": "gate", "message": "How many minutes late?", "flight_id": "AA1482"}).json()
    assert r["refused"]
    r = client.post("/api/v1/assistant", json={"role": "gate", "message": "Draft an announcement", "flight_id": "AA1482"}).json()
    assert not r["refused"] and "1482" in r["draft"]


def test_gate_checklist_ticks_are_saved():
    url = "/api/v1/flights/AA1482/actions"
    assert client.put(f"{url}/0", json={"done": True}).status_code == 200
    a = client.get("/api/v1/flights/AA1482/alert", params={"date": "2015-12-17"}).json()
    assert [t["index"] for t in a["done_actions"]] == [0] and a["done_actions"][0]["action"] == a["gate_actions"][0]
    assert any(t["flight_id"] == "AA1482" for t in client.get("/api/v1/actions").json())
    assert client.put(f"{url}/0", json={"done": False}).json() == {"done_actions": []}
    assert client.put(f"{url}/99", json={"done": True}).status_code == 422


def test_what_if_warns_about_the_planes_other_flights(monkeypatch):
    from datetime import date
    from delay_ahead.api import aggregations
    leg = dict(AIRLINE="AA", TAIL_NUMBER="N1", DATE=date(2025, 12, 1))
    prev = {**leg, "id": "p", "FLIGHT_NUMBER": 1, "ORIGIN_AIRPORT": "ORD", "DESTINATION_AIRPORT": "LGA", "SCHEDULED_DEPARTURE": 800, "SCHEDULED_ARRIVAL": 1100}
    f = {**leg, "id": "f", "FLIGHT_NUMBER": 2, "ORIGIN_AIRPORT": "LGA", "DESTINATION_AIRPORT": "ORD", "SCHEDULED_DEPARTURE": 1200, "SCHEDULED_ARRIVAL": 1400}
    nxt = {**leg, "id": "n", "FLIGHT_NUMBER": 3, "ORIGIN_AIRPORT": "ORD", "DESTINATION_AIRPORT": "LGA", "SCHEDULED_DEPARTURE": 1500, "SCHEDULED_ARRIVAL": 1800}
    monkeypatch.setattr(aggregations.scorer, "flights", lambda on: [prev, f, nxt])
    on = date(2025, 12, 1)
    assert aggregations.aircraft_conflicts(f, on, 12 * 60, 14 * 60) == []
    assert "11:30 at the earliest" in aggregations.aircraft_conflicts(f, on, 11 * 60, 13 * 60)[0]
    assert "must land by 14:30" in aggregations.aircraft_conflicts(f, on, 13 * 60, 15 * 60)[0]
    assert aggregations.aircraft_conflicts(f, date(2025, 12, 2), 11 * 60, 13 * 60) == []
    assert "11:30 at the earliest" in aggregations.aircraft_conflicts(f, on, -60, 60)[0]  # moved to 11 PM the day before


def test_later_flights_and_specific_actions(monkeypatch):
    from datetime import date
    from delay_ahead.api import aggregations
    on, leg = date(2025, 12, 1), dict(AIRLINE="AA", TAIL_NUMBER="N9")
    prev = {**leg, "id": "p", "FLIGHT_NUMBER": 1, "ORIGIN_AIRPORT": "ORD", "DESTINATION_AIRPORT": "LGA", "SCHEDULED_DEPARTURE": 800, "SCHEDULED_ARRIVAL": 1100}
    f = {**leg, "id": "f", "FLIGHT_NUMBER": 2, "ORIGIN_AIRPORT": "LGA", "DESTINATION_AIRPORT": "ORD", "SCHEDULED_DEPARTURE": 1200, "SCHEDULED_ARRIVAL": 1400}
    nxt = {**leg, "id": "n", "FLIGHT_NUMBER": 3, "ORIGIN_AIRPORT": "ORD", "DESTINATION_AIRPORT": "LGA", "SCHEDULED_DEPARTURE": 1430, "SCHEDULED_ARRIVAL": 1700}
    monkeypatch.setattr(aggregations.scorer, "flights", lambda on: [nxt, f, prev])
    aggregations._planes.cache_clear()
    plane = aggregations.plane_day(f, on)
    assert plane["next_turn_minutes"] == 30 and plane["inbound"]["flight"] == "AA 1"
    assert aggregations.impact(f, on, 0.3) == {"later_flights_count": 1, "priority": 0.6, "impact": "1 more flight on this plane today · only 30 min to turn around"}
    steps = aggregations.planner_steps("High", plane)
    assert steps[0].startswith("Add turnaround time before AA 3") and not any("lands on time" in t for t in steps)
    assert aggregations.gate_steps("High", plane, [])[-1] == "Check that AA 1 from O'Hare lands on time"
    assert aggregations.gate_steps("High", plane, [{"tight": True}, {"tight": False}])[0] == "Warn the 1 passenger connecting in under 45 min"
    assert aggregations.planner_steps("Low", plane) == ["No action needed"]
    aggregations._planes.cache_clear()


def test_planner_ticks_and_flags_are_saved():
    url = "/api/v1/flights/AA1482"
    assert client.put(f"{url}/actions/0", params={"role": "planner"}, json={"done": True}).status_code == 200
    a = client.get(f"{url}/alert", params={"date": "2015-12-17"}).json()
    assert a["planner_done_actions"][0]["action"] == a["planner_actions"][0] and a["done_actions"] == []
    client.put(f"{url}/actions/0", params={"role": "planner"}, json={"done": False})

    assert client.put(f"{url}/flag", json={"flagged": True}).json() == {"flagged": True}
    assert client.get(f"{url}/alert").json()["flagged"] is True
    assert [r["id"] for r in client.get("/api/v1/flights", params={"flagged": True}).json()["items"]] == ["AA1482"]
    client.put(f"{url}/flag", json={"flagged": False})
    assert client.get("/api/v1/flights", params={"flagged": True}).json()["total"] == 0


def test_what_if_uses_the_flights_day_for_sample_flights():
    r = client.post("/api/v1/predict", json={"flight_id": "AA1482", "date": "2015-12-21"}).json()
    assert r["scheduled"]["date"] == "2015-12-21" and r["prediction"]["date"] == "2015-12-21"
