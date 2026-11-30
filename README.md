# Delay Ahead

Delay Ahead predicts the risk that a scheduled U.S. domestic flight arrives **15 or more minutes late** (the DOT on-time standard). It gives each flight a **Low**, **Medium**, or **High** risk tier, the top 3 reasons, and a list of recommended actions.

One shared model serves two views in one web app:

- **Operations Planner** (desktop): day picker, KPI cards with actions (including a step-by-step review of high-risk flights), a clickable risk heatmap (airport × hour), a sortable flight list with a detail drawer, and a what-if simulator.
- **Gate Agent** (desktop): a departures watchlist with high-risk flights pinned, and an alert card with the risk tier, the reasons, and the action checklist.

Switch roles from the profile button in the bottom-left of the sidebar. A guardrailed assistant pop-up explains a flight's score or drafts a passenger announcement.

Full requirements: [`delay_ahead_prd.md`](delay_ahead_prd.md). Training plan: [`docs/training_plan.md`](docs/training_plan.md).

Dataset: [2015 Flight Delays and Cancellations](https://www.kaggle.com/datasets/usdot/flight-delays) (U.S. DOT, CC0).

## Architecture

```
┌──────────────────────── offline (Python) ────────────────────────┐
 Kaggle CSV → Parquet → clean → split → features → train → models/
                                                  → evaluate → reports/
 models/ → batch_score → data/processed/ (scored flights, Parquet/SQLite)
└──────────────────────────────────────────────────────────────────┘

┌──────────────────────── online ──────────────────────────────────┐
 FastAPI (src/delay_ahead/api, /api/v1)  ←── HTTP ──  Next.js (frontend/)
   POST /predict                    live score, what-if simulator    /planner
   GET  /dashboard/summary          KPIs + heatmap                   /planner/what-if
                                                                     /gate
   GET  /flights                    flight table + watchlist
   GET  /flights/{id}/alert         flight drawer + gate agent alert card
   GET  /meta                       airlines, airports, risk bands, demo date
   POST /assistant                  guardrailed assistant (no minutes, no rebooking)
└──────────────────────────────────────────────────────────────────┘
```

The front end does not load the model. It only calls the API, so both views always give the same answer for the same flight.

## Folder structure

```
predict-flight-delays/
├── delay_ahead_prd.md          Product requirements
├── docs/training_plan.md       Model training plan
├── configs/default.yaml        Settings: paths, split, model, risk-tier limits
├── data/                       raw/, interim/, processed/ (not in git)
├── models/                     Saved models and encoders (not in git)
├── notebooks/                  Data exploration
├── reports/                    Metrics and figures
├── src/delay_ahead/            Python backend package
│   ├── data/                   download (CSV → Parquet), clean, split
│   ├── features/               Feature building and encoders
│   ├── models/                 Baselines and the production model
│   ├── training/               Training
│   ├── evaluation/             Metrics and model-vs-baseline comparison
│   ├── inference/              predict, explain (SHAP), actions, batch_score
│   └── api/                    FastAPI app, schemas, dashboard aggregations
├── frontend/                   Next.js + Tailwind web app
│   └── src/
│       ├── app/                /planner, /planner/what-if, /gate (/ redirects to /planner)
│       ├── components/         AppShell (sidebar, role switch, assistant), planner/, gate/
│       └── lib/                api.ts (client + base URL), types.ts, format.ts
└── tests/
```

## Setup

Backend (Python 3.11+):
```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

Frontend (Node 20+):
```bash
cd frontend && npm install
```

To download the data, you need a Kaggle account and an API token (see the [kagglehub docs](https://github.com/Kaggle/kagglehub)).

## Run

```bash
python -m delay_ahead.data.download              # 1. Get raw data, convert to Parquet
python -m delay_ahead.data.clean                 # 2. Clean, remove leakage columns
python -m delay_ahead.data.split                 # 3. Split by week blocks
python -m delay_ahead.features.build             # 4. Make features
python -m delay_ahead.training.train             # 5. Train
python -m delay_ahead.evaluation.evaluate        # 6. Compare with baselines
python -m delay_ahead.inference.batch_score      # 7. Score flights for the dashboard

uvicorn delay_ahead.api.main:app --reload        # API on http://localhost:8000
cd frontend && npm run dev                       # Web app on http://localhost:3000
```

Run tests with `pytest`.

## Web app: sample scorer until batch scoring is done

Until steps 7 (`batch_score`) and the live model in the API are wired in, the API serves **66 sample flights** (all 14 airlines, real routes, `flights.csv` column names) from `src/delay_ahead/api/sample_data/` through `SampleScorer` in `src/delay_ahead/api/scoring.py`. Its probabilities are scaled to the real model's calibrated range, and the risk tiers come from `risk_bands` in `models/final/config.yaml` (Low < 0.15 ≤ Medium < 0.29 ≤ High).

To switch to the real model:
1. Write `ModelScorer` in `api/scoring.py` with the same `explain(flight, on, dep_minutes=None, leg=None)` and `heatmap(on)` methods. `explain` loads `models/final`, builds the feature row (with the what-if overrides), returns the calibrated probability and SHAP contributions grouped into the keys in `inference/explain.py` (`COLUMNS`). Then set `scorer = ModelScorer()`.
2. Point `load_flights()` in `api/aggregations.py` at the batch-scored Parquet/SQLite file.

The demo "today" is Thu 17 Dec 2015, 16:40 (`api/reference.py`). The DOT data has no gate numbers, so the gate view lists one airline's departures from one airport (American at O'Hare).

## Cleanup

```bash
rm -rf data/raw/* data/interim/* data/processed/* models/* .venv frontend/node_modules frontend/.next
```
