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
    r = client.post("/api/v1/predict", json={"flight_id": "AA1482", "date": "2015-12-17", "scheduled_departure": 800}).json()
    assert r["prediction"]["delay_probability"] < r["scheduled"]["delay_probability"]
    assert r["model_input"]["SCHEDULED_DEPARTURE"] == 800
    assert len(r["hourly_curve"]) == 24


def test_predict_rejects_other_years_and_bad_times():
    assert client.post("/api/v1/predict", json={"flight_id": "AA1482", "date": "2016-01-01"}).status_code == 422
    assert client.post("/api/v1/predict", json={"flight_id": "AA1482", "scheduled_departure": 1875}).status_code == 422
    assert client.post("/api/v1/predict", json={"flight_id": "XX1"}).status_code == 404


def test_assistant_guardrails():
    r = client.post("/api/v1/assistant", json={"role": "gate", "message": "How many minutes late?", "flight_id": "AA1482"}).json()
    assert r["refused"]
    r = client.post("/api/v1/assistant", json={"role": "gate", "message": "Draft an announcement", "flight_id": "AA1482"}).json()
    assert not r["refused"] and "1482" in r["draft"]
