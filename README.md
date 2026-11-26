# Delay Ahead

Delay Ahead predicts the risk that a scheduled U.S. domestic flight arrives **15 or more minutes late** (the DOT on-time standard). It gives each flight a **Low**, **Medium**, or **High** risk tier, the top 3 reasons, and a list of recommended actions.

One shared model serves two views in one web app:

- **Operations Planner** (desktop): filters, KPI cards, a risk heatmap (airport × hour), a flight table, and a what-if simulator.
- **Gate Agent** (mobile): a flight watchlist and an alert card with the risk tier, the reasons, and the action list.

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
   GET  /dashboard/summary          KPIs + heatmap                   /gate
   GET  /flights                    flight table + watchlist
   GET  /flights/{id}/alert         gate agent alert card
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
│       ├── app/                / (role switcher), /planner, /gate
│       ├── components/         planner/ and gate/ view components
│       └── lib/api.ts          API base URL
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

## Cleanup

```bash
rm -rf data/raw/* data/interim/* data/processed/* models/* .venv frontend/node_modules frontend/.next
```
