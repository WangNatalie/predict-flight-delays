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
 FastAPI (src/delay_ahead/api, /api/v1)  ←── HTTP ──  Next.js (app/)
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
│   ├── api/                    FastAPI app, schemas, dashboard aggregations
│   └── agent/                  LLM chat assistant (Groq): router, tools, terminal tester
├── app/                        Next.js + Tailwind web app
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
cd app && npm install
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
# 7. Score the demo flights (Dec 2025 – Feb 2026). First download the 3 BTS monthly zips
#    (URL in src/delay_ahead/data/bts.py) to data/raw/bts/
python -m delay_ahead.data.bts
python -m delay_ahead.inference.batch_score --flights data/interim/bts_flights.parquet

uvicorn delay_ahead.api.main:app --reload        # API on http://localhost:8000
cd app && npm run dev                            # Web app on http://localhost:3000
```

Run tests with `pytest`.

## Web app data

After step 7, the API serves AA flights from Dec 1, 2025 to Feb 28, 2026 through `ModelScorer` and runs the model live for what-if changes. Without `data/processed/scored_flights.parquet` (or with `DELAY_AHEAD_SAMPLE=1`, as in the tests), it serves **66 sample flights** from `src/delay_ahead/api/sample_data/` through `SampleScorer`. Risk tiers come from `risk_bands` in `models/final/config.yaml`.

The demo "today" is Mon 1 Dec 2025, 16:40 (`demo.today` in `configs/default.yaml`). The planner sees the American Airlines network. The DOT data has no gate numbers, so the gate view lists American's departures from O'Hare.

## Chat assistant (LLM on Groq)

The "Ask assistant" chat uses the agent in `src/delay_ahead/agent/` with `qwen/qwen3.8-27b` on Groq (settings: `agent:` in `configs/default.yaml`). Put your key (from console.groq.com) in a `.env` file at the repo root, then restart the API. `.env` is in `.gitignore`; a key set in the shell takes priority.

```bash
cp .env.example .env                             # then fill in GROQ_API_KEY=
python -m delay_ahead.agent.cli                  # optional terminal tester: /role, /reset, exit
```

Without a key, or when the API cannot be reached, the chat uses the rule-based replies in `api/assistant.py`. Gate announcement drafts always use the rule-based text.

Each message goes through 4 steps:
1. **Guardrail:** `guardrail()` from `api/assistant.py` refuses minutes, exact times and rebooking before the LLM runs.
2. **Route:** the LLM returns JSON with the intent, flight, airport and date words; regex backs it up.
3. **Act:** a tool in `agent/tools.py` gets the flight or airport from `api/aggregations.py`, so it shows the same numbers as the web app.
4. **Respond:** the LLM writes the reply from the tool result only. The fixed actions from `inference/actions.py` are added by code.

## Deploy

The web app goes to Vercel. The API is too large for Vercel functions, so it runs from the `Dockerfile` on a container host such as Render.

1. **API on Render:** New → Web Service → this repo → runtime Docker. Environment: `GROQ_API_KEY`, and `CORS_ORIGINS=https://<your-app>.vercel.app`.
2. **Web app on Vercel:** import this repo, Root Directory `app`. Environment: `NEXT_PUBLIC_API_URL=https://<your-api>.onrender.com`.

The image includes the scored demo flights (`data/processed/*.parquet`, in git). Anyone with the link can use the app and the Groq key.

## Cleanup

```bash
rm -rf data/raw/* data/interim/* data/processed/* models/* .venv app/node_modules app/.next
```
