# Product Requirements Document (PRD): Delay Ahead

| Field | Details |
|---|---|
| **Product Name** | Delay Ahead: Flight Delay Risk Prediction Platform |
| **Team** | Flight J2-AGNO (Allison Ye, Gloria Qi, Jamie Gao, Jibbe Hamers, Natalie Wang, Olivier Bugajski) |
| **Course / Milestone** | 4675 Programming for Business Applications — AI Project |
| **Document Status** | Draft v1.0 (MVP Specification) |
| **Target Users** | Airline Operations Planners (Desktop) & Gate Agents (Mobile) |

---

## 1. Executive Overview & Problem Statement

Airlines typically respond to flight delays reactively—after an aircraft is already late—triggering cascading missed connections, crew overtime, and high passenger rebooking costs. Under the U.S. Department of Transportation (DOT) Bureau of Transportation Statistics standard, a flight is officially delayed when it arrives at the gate 15 minutes or more after its scheduled arrival time.

**Delay Ahead** is an AI-powered operational decision-support application built on the 2015 U.S. DOT Flight Delays and Cancellations dataset (roughly 5.8 million domestic flights). Using a single shared machine learning model trained strictly on pre-departure schedule data, the system classifies every scheduled flight into **Low**, **Medium**, or **High** delay risk tiers and surfaces tailored, actionable workflows across two distinct interfaces: a strategic desktop dashboard for Operations Planners and a rapid mobile alert view for Gate Agents.

---

## 2. Target Users & Jobs to Be Done (JTBD)

Although both user groups rely on the same underlying probability score, their time horizons, data density needs, and decision contexts differ sharply.

### Persona 1: Operations Planner (Strategic / Days to Weeks Ahead)
* **Context:** Works at a desktop monitor managing network-wide or hub-level schedules across hundreds or thousands of flights.
* **Primary JTBD:** *When I am finalizing weekly crew rosters, gate assignments, and turnaround buffers, I want to see aggregated delay risk across routes, airports, and time-of-day blocks, so I can proactively allocate backup crews, pad tight turnarounds, or stage spare aircraft where knock-on delays are most likely.*
* **Secondary JTBD:** *When I spot a high-risk route or peak congestion window, I want to drill down into specific flights and test schedule adjustments, so I can quantify how shifting departure times or buffers reduces overall network risk.*

### Persona 2: Gate Agent (Tactical / T-4 Hours to Departure)
* **Context:** Works on their feet at the boarding gate under intense time pressure, managing one flight at a time with limited screen space.
* **Primary JTBD:** *When I am preparing to board a specific flight, I want an instant Low/Medium/High risk badge paired with the top 2–3 plain-English reasons and a clear action checklist, so I can warn passengers and rebook tight connections before the delay cascades.*
* **Secondary JTBD:** *When a passenger questions a proactive rebooking or gate announcement, I want a simple, trustworthy explanation of why the flight is flagged, so I can communicate confidently without deciphering raw model statistics.*

---

## 3. Front-End Specifications

The front end is structured as a single web application with two role-based views (accessible via a top-level role switcher for demo purposes) that adapt to desktop and mobile viewports.

### View A: Operations Planner Dashboard (Desktop-First)

1. **Global Filter Bar:** Filter flights by Date Range / Month, Day of Week, Airline, Origin Airport, Destination Airport, and Risk Tier (Low / Medium / High).
2. **Executive KPI Strip:** Four top-level metric cards updating dynamically with filters:
   * Total Scheduled Flights
   * High-Risk Flight Count & Share (%)
   * Average Predicted Delay Probability (%)
   * Highest-Risk Hub / Time Window
3. **Congestion & Risk Heatmap:** A matrix visualizing average predicted delay risk by **Origin Airport (or Route)** vs. **Scheduled Departure Hour (00:00–23:00)**, highlighting afternoon/evening knock-on congestion clusters.
4. **Prioritized Flight Schedule Table:** Sortable, searchable table displaying Flight Number, Airline, Route (Origin to Destination), Scheduled Departure, Predicted Risk Score (%), Risk Tier Badge, and Top Risk Driver. Clicking any row opens a side drawer with full feature breakdown.
5. **Schedule "What-If" Simulator (Interactive Demo Tool):** Allows a planner to select a route, airline, date, and departure time—then adjust inputs (e.g., shifting a 6:00 PM departure to 8:00 AM or changing the day of week) to see the live predicted risk change in real time.

### View B: Gate Agent Alert Feed (Mobile-First)

1. **Quick Flight Lookup & Active Watchlist:** Search bar by Flight Number or Route, plus a chronological feed of upcoming departures sorted by departure time with High-Risk flights pinned to the top.
2. **Flight Risk Alert Card:** High-contrast, glanceable card designed for 3-second comprehension:
   * **Header:** Flight ID, Route, Scheduled Departure Time.
   * **Risk Banner:** Color-coded status (**Green = Low**, **Amber = Medium**, **Red = High**) with probability percentage.
   * **"Why It's Flagged" (Top 3 Risk Drivers):** Plain-English explanations translated from model feature attributions (e.g., *"Evening departure window (7:15 PM) has high historical hub congestion"*, *"Tight scheduled turnaround on this aircraft tail"*, *"High-delay origin corridor: ORD to LGA"*).
   * **Recommended Action Playbook:** Rule-based, checkable operational actions mapped to the risk tier.

### Risk Tier Mapping & Prescriptive Playbook

| Risk Tier | Predicted Probability Range (Tunable via Validation) | Planner Action (Desktop) | Gate Agent Action (Mobile) |
|---|---|---|---|
| **Low** | Less than 25% | Standard crew & gate allocation | Standard boarding; no proactive alerts |
| **Medium** | 25% to 54% | Monitor turnaround buffer; flag for standby crew awareness | Pre-identify passengers with connections under 45 minutes; prepare standby messaging |
| **High** | 55% or greater | Assign backup crew, add turnaround buffer, or stage spare aircraft | Proactively notify passengers with tight connections; initiate early rebooking options; coordinate gate hold |

---

## 4. Back-End & Machine Learning Architecture

### 4.1 Data Ingestion & Cleaning Pipeline
The pipeline ingests the three Kaggle CSV files (`flights.csv`, `airlines.csv`, and `airports.csv`) totaling ~5.8 million rows and 31 columns in `flights.csv`.

* **Memory & Sampling Strategy:** Because 5.8 million rows can strain standard local memory in Pandas, use **Polars** or chunked processing to convert raw CSVs to Parquet, then generate a **stratified sample** (preserving monthly, airline, and delay-rate distributions) for rapid model iteration and a full/larger hold-out set for final evaluation.
* **Target Variable Definition:** Binary classification target `IS_DELAYED = 1` if `ARRIVAL_DELAY` is 15 minutes or greater, else `0` (positive class rate is approximately 18.9%).
* **Critical Data Cleaning Rules:**
  * **Cancelled & Diverted Flights:** Filter to completed flights (`CANCELLED == 0` and `DIVERTED == 0`) since cancelled flights lack actual arrival times; document this exclusion clearly.
  * **Timestamp Parsing:** Convert `HHMM` integer fields (`SCHEDULED_DEPARTURE`, `SCHEDULED_ARRIVAL`, e.g., `1536` for 3:36 PM or `16` for 00:16 AM) into minutes-since-midnight and cyclical sine/cosine features.
  * **Airport Code Normalization:** Handle the known dataset quirk where October 2015 contains 5-digit numerical FAA airport IDs instead of 3-letter IATA codes by either mapping them via a DOT airport crosswalk table or excluding/flagging unmapped records.
  * **Joins:** Enrich `AIRLINE` and airport codes with human-readable names, cities, states, and coordinates from `airlines.csv` and `airports.csv` for front-end display.

### 4.2 Strict Anti-Leakage Feature Specification

To guarantee the model only uses information available *before* departure, all post-departure columns must be dropped prior to train/test splitting.

| Category | Columns / Features | Rationale |
|---|---|---|
| **Included Raw Pre-Departure Features** | `MONTH`, `DAY`, `DAY_OF_WEEK`, `AIRLINE`, `ORIGIN_AIRPORT`, `DESTINATION_AIRPORT`, `SCHEDULED_DEPARTURE`, `SCHEDULED_ARRIVAL`, `SCHEDULED_TIME`, `DISTANCE` | Known days to weeks in advance when schedules are published. |
| **Engineered Features (Computed on Train Fold Only)** | Cyclical time encodings (hour/month sin & cos), Route ID (`ORIGIN_DEST`), Scheduled departure hour bucket, Airport hourly departure volume (congestion proxy), Historical route/airline/origin delay rates (target-encoded inside CV folds to prevent leakage), Aircraft daily leg sequence (derived from `TAIL_NUMBER` + `SCHEDULED_DEPARTURE` to capture knock-on delay buildup) | Captures time-of-day congestion and cascading aircraft rotation effects without leaking future outcomes. |
| **Explicitly Excluded (Data Leakage)** | `DEPARTURE_TIME`, `DEPARTURE_DELAY`, `TAXI_OUT`, `WHEELS_OFF`, `ELAPSED_TIME`, `AIR_TIME`, `WHEELS_ON`, `TAXI_IN`, `ARRIVAL_TIME`, `ARRIVAL_DELAY` (target only), `AIR_SYSTEM_DELAY`, `SECURITY_DELAY`, `AIRLINE_DELAY`, `LATE_AIRCRAFT_DELAY`, `WEATHER_DELAY`, `CANCELLED`, `CANCELLATION_REASON`, `DIVERTED` | Recorded during or after the flight; including any of these invalidates pre-departure prediction. |

### 4.3 Modeling, Calibration & Explainability
* **Train / Validation / Test Split:** Use a stratified split (or temporal split—e.g., training on earlier months and testing on held-out dates—to simulate real-world forecasting) while ensuring all target-encoding statistics are fit strictly on the training set.
* **Model Progression:**
  1. **Naive Baseline:** Historical delay rate per route (the exact benchmark defined in the Outcome Assessment).
  2. **Interpretable Linear Baseline:** Logistic Regression with class weighting.
  3. **Production Candidate Models:** Gradient Boosted Decision Trees (**LightGBM**, **XGBoost**, or **CatBoost**), which natively handle high-cardinality categorical features and nonlinear time-of-day/airport interactions.
* **Class Imbalance Handling:** Because delayed flights represent ~18.9% of records, avoid optimizing for raw accuracy. Tune classification thresholds on the validation set using Precision-Recall curves to balance catching real delays (Recall) against alert fatigue (Precision).
* **Probability Calibration:** Apply isotonic or Platt scaling (if using class weights) so predicted percentages displayed on the UI reflect true empirical probabilities.
* **Explainability Layer (SHAP):** Use `TreeExplainer` (SHAP) on the selected tree model to extract the top 3 positive/negative feature contributions per flight, mapped via a translation dictionary into plain-English reason strings for Gate Agents.

### 4.4 Back-End API & Tech Stack

**Recommended Student-Friendly Stack:**
* **Data & ML:** Python (`polars` / `pandas`, `scikit-learn`, `lightgbm` or `catboost`, `shap`, `joblib`).
* **Back-End API:** FastAPI (Python) serving the serialized model artifact and pre-aggregated Parquet/SQLite tables for fast dashboard filtering.
* **Front-End:** React / Next.js + Tailwind CSS (for a polished dual-view desktop/mobile web app) OR Streamlit (if optimizing for rapid single-language Python development with custom CSS for the mobile gate-agent view).

**Core API Endpoints (if using FastAPI + React/Next.js):**

| Endpoint | Method | Purpose | Key Payload / Response |
|---|---|---|---|
| `/api/v1/predict` | `POST` | Live risk scoring for the Planner "What-If" Simulator: re-score one scheduled flight with changed schedule inputs | **In:** `flight_id` (a flight in the schedule, e.g. `AA1594-ORD-20251201`), `date`, optional `scheduled_departure` (HHMM) and `leg_of_day`. Airline, route and distance come from the flight, because they define it. **Out:** `prediction` (`delay_probability`, `risk_tier`), `scheduled` (the unchanged flight, for comparison), `top_drivers[]`, `recommended_actions[]`, `contributions[]`, `hourly_curve[]`, `best_nearby`. |
| `/api/v1/dashboard/summary` | `GET` | Powers Operations Planner KPI strip and heatmap | **Query Params:** `month`, `airline`, `origin`, `risk_tier`. **Out:** Aggregated KPIs, airport-by-hour risk matrix, top risky routes. |
| `/api/v1/flights` | `GET` | Powers Planner flight table and Gate Agent watchlist | **Query Params:** `origin`, `date`, `flight_number`, `risk_tier`, `limit`. **Out:** Paginated list of scored flights. |
| `/api/v1/flights/{flight_id}/alert` | `GET` | Powers Gate Agent mobile detail card | **Out:** Flight metadata, risk badge, top 3 plain-English SHAP drivers, prescriptive action checklist. |

**Sample `/api/v1/predict` request** (move AA 1594 ORD→LGA from 16:45 to 08:00):
```json
{ "flight_id": "AA1594-ORD-20251201", "date": "2025-12-01", "scheduled_departure": 800 }
```

**Sample `/api/v1/predict` JSON Response** (main fields; the API also returns `scheduled`, `contributions`, `hourly_curve`, `best_nearby` and `model_input`):
```json
{
  "flight_summary": {
    "airline": "AA",
    "route": "ORD -> LGA",
    "scheduled_departure": "18:45",
    "day_of_week": "Friday"
  },
  "prediction": {
    "delay_probability": 0.64,
    "risk_tier": "High",
    "threshold_definition": "Arrival delay >= 15 minutes"
  },
  "top_drivers": [
    {
      "feature": "SCHEDULED_DEPARTURE_HOUR",
      "impact": "+0.18",
      "label": "Peak evening departure window (6:00 PM - 7:00 PM) with high knock-on congestion"
    },
    {
      "feature": "ORIGIN_AIRPORT",
      "impact": "+0.12",
      "label": "High historical congestion at Chicago O'Hare (ORD)"
    },
    {
      "feature": "AIRCRAFT_LEG_NUMBER",
      "impact": "+0.09",
      "label": "4th scheduled leg of the day for this aircraft (elevated late-aircraft risk)"
    }
  ],
  "recommended_actions": [
    "Notify passengers with connections under 45 minutes.",
    "Pre-stage rebooking options for tight connecting itineraries.",
    "Alert gate operations to verify inbound aircraft turnaround status."
  ]
}
```

---

## 5. Outcome Assessment & Success Metrics

### Offline Model Evaluation (Academic Deliverable)
* **Primary Benchmark:** Beat the naive route-historical-delay-rate baseline on held-out test flights across **Recall**, **Precision**, **F1-Score**, and **PR-AUC** (Precision-Recall Area Under the Curve).
* **Discrimination Target:** Achieve ROC-AUC greater than 0.70–0.75 using pre-departure schedule features only (recognizing that weather is absent from the dataset).
* **Calibration Check:** Predicted High-Risk flights must exhibit a meaningfully higher observed delay rate than Medium-Risk and Low-Risk tiers on the held-out test set.

### Operational Pilot Metrics (Business Deployment Blueprint)
* **Alert Trust & Precision:** Maintain a false-alarm rate low enough that Gate Agents act on at least 70% of High-Risk flags during a single-hub pilot.
* **Missed Connections:** Measurable reduction in unassisted missed connections and emergency rebooking costs on flagged flights compared to a control period.
* **On-Time Performance (OTP):** Improvement in the percentage of pilot-hub flights arriving within 15 minutes of scheduled arrival time.

---

## 6. Non-Functional Requirements, Risks & Scope Boundaries

### Non-Functional Requirements
* **Inference Latency:** Single-flight predictions (`/predict`) must return in less than 500 ms; filtered dashboard aggregations must load in less than 2 seconds.
* **Explainability:** Every Medium and High risk score must be accompanied by human-readable drivers—never a "black box" percentage alone.
* **Responsiveness:** The Gate Agent view must render cleanly on mobile screen widths (375 px to 430 px) with touch-friendly controls.

### Key Risks & Mitigations
* **Missing Weather Data:** Severe weather is a major driver of flight delays not present in the 2015 DOT CSV. *Mitigation:* Frame the tool explicitly as a **structural & schedule-congestion risk baseline**; document weather API integration (e.g., NOAA/METAR forecasts) as the top v2 enhancement.
* **Data Vintage (2015):** Airline networks and schedules have evolved since 2015. *Mitigation:* Emphasize structural patterns that persist today (hub-and-spoke congestion, evening knock-on effects, seasonal peaks) and design the pipeline to accept newer BTS monthly CSVs with zero schema changes.
* **Alert Fatigue:** Over-flagging flights will cause Gate Agents to ignore the tool. *Mitigation:* Expose threshold tuning in evaluation and reserve the "High" tier for the top risk band where precision is highest.

### Scope Boundaries (MVP vs. v2 Roadmap)

| In-Scope (Course MVP) | Out-of-Scope (Post-MVP / v2 Roadmap) |
|---|---|
| End-to-end ML pipeline on sampled 2015 DOT dataset with strict leakage prevention | Live real-time flight telemetry / ADS-B radar feeds |
| Baseline vs. ML model comparison dashboard / evaluation notebook | Real-time weather API integration (METAR/TAF) |
| Interactive Desktop Operations Planner view + What-If Simulator | Direct write-back integration into airline PSS / Sabre / Amadeus rebooking systems |
| Mobile-responsive Gate Agent alert card with SHAP-based reasons and action playbook | Automated SMS/push notifications to passengers |
| Role switcher to demo both user personas seamlessly | Role-based enterprise SSO authentication |