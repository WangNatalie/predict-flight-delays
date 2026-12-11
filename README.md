# Delay Ahead

Delay Ahead predicts the risk that a scheduled U.S. domestic flight arrives **15 or more minutes late** (the DOT on-time standard). It uses only data that is known before departure. For each flight it gives a calibrated probability, a **Low**, **Medium**, or **High** risk tier, the top 3 reasons, and a list of recommended actions.

One shared model serves two views in one web app:

- **Operations Planner** (desktop): day picker, KPI cards with actions (including a step-by-step review of high-risk flights), a clickable risk heatmap (airport × hour), a sortable flight list with a detail drawer, and a what-if simulator.
- **Gate Agent** (desktop): a departures watchlist with high-risk flights pinned, and an alert card with the risk tier, the reasons, and the action checklist.

Switch roles from the profile button in the bottom-left of the sidebar. A guardrailed assistant pop-up explains a flight's score or drafts a passenger announcement. It does not give delay minutes, exact times or rebooking advice.

The demo shows the **American Airlines (AA)** network. The demo "today" is Mon 1 Dec 2025, 16:40. The gate view lists AA departures from Chicago O'Hare (ORD), because the DOT data has no gate numbers.

## Local quick start

The trained model (`models/final/`) and the scored demo flights (`data/processed/*.parquet`) are in git. You do not need to download data or train to run the app.

Requirements: Python 3.11+, Node 20+.

```bash
# 1. Backend
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
uvicorn delay_ahead.api.main:app --reload        # API on http://localhost:8000 (docs at /docs)

# 2. Frontend (in a second terminal)
cd frontend
npm install
npm run dev                                      # Web app on http://localhost:3000
```

The web app calls `http://localhost:8000` by default. To use a different API, set `NEXT_PUBLIC_API_URL`.

Optional, for the LLM chat: copy `.env.example` to `.env` and set `GROQ_API_KEY` (from console.groq.com), then restart the API. Without a key, the chat uses rule-based replies.

Run tests with `pytest`. The tests use 66 sample flights (`DELAY_AHEAD_SAMPLE=1`), not the real model.

## Folders

```
backend/delay_ahead/   Python: data pipeline, model, FastAPI (api/), chat agent (agent/)
frontend/              Next.js web app; pages in src/app/, UI in src/components/
models/final/          The trained model the API loads
data/processed/        Scored demo flights the API serves
configs/  tests/  Dockerfile (API image)
```

## Data

| Use | Source | Rows |
|---|---|---|
| Training, validation, test | [2015 Flight Delays and Cancellations](https://www.kaggle.com/datasets/usdot/flight-delays) (U.S. DOT, CC0), all airlines | 5.71M completed flights (18.9% late) |
| Demo flights in the app | [BTS On-Time Reporting](https://transtats.bts.gov/) monthly files, Dec 2025 – Feb 2026, AA mainline only | 229,417 flights over 90 days |

- **Target:** `IS_DELAYED` = arrival delay ≥ 15 minutes. Cancelled and diverted flights are removed.
- **No leakage:** all post-departure columns (actual times, delay causes, taxi times, `CANCELLED`, `DIVERTED`) are removed. Tail-number ground time is also removed, because aircraft swaps on bad days leak the outcome.
- **October 2015 airport codes:** the source uses numeric DOT IDs for October. They are mapped back to airport codes (all 307 IDs mapped, 0 rows dropped).
- **Split by week blocks:** week number mod 5 → 0–2 train (3.52M), 3 validation (1.09M), 4 test (1.10M). Each set has flights from every season.
- **No weather data** (out of scope for v1).

### Retrain from raw data

If you'd like to retrain from the dataset on Kaggle, you need a Kaggle account and an API token (see the [kagglehub docs](https://github.com/Kaggle/kagglehub)).

```bash
python -m delay_ahead.data.download              # 1. Get raw data, convert to Parquet
python -m delay_ahead.data.clean                 # 2. Clean, remove leakage columns
python -m delay_ahead.data.split                 # 3. Split by week blocks
python -m delay_ahead.features.build             # 4. Make features
python -m delay_ahead.training.train             # 5. Train (writes models/<run>/)
python -m delay_ahead.evaluation.evaluate        # 6. Compare with baselines on test
python -m delay_ahead.evaluation.compare_models  # 7. Optional: other model types
# 8. Score the demo flights. First download the 3 BTS monthly zips
#    (URL in backend/delay_ahead/data/bts.py) to data/raw/bts/
python -m delay_ahead.data.bts
python -m delay_ahead.inference.batch_score --flights data/interim/bts_flights.parquet
```

`data.sample_fraction` in `configs/default.yaml` uses a smaller sample for development. Set it to 1.0 for a full run. The app loads the model from `models/final/`, so copy a new run there to use it.

## Model

**LightGBM** (gradient-boosted decision trees), binary objective, no class weights, early stopping on validation. An **isotonic regression** fit on validation calibrates the output, so a score of 0.30 means about 30% of such flights arrive late.

26 pre-departure features:

- **Categories:** airline, origin, destination, route.
- **Time:** month, day of week, departure and arrival hour (with sin/cos versions), days to / since the nearest federal holiday (capped at 7).
- **Flight:** distance, scheduled time, leg number of the aircraft's day, schedule padding (scheduled time − route median).
- **Congestion:** scheduled departures / arrivals in the same airport-hour, and that count ÷ the airport's 90th-percentile hour.
- **History:** route, origin, destination and airline delay rates (target-encoded out of fold on train).

**Risk tiers** (calibrated probability, frozen on validation): Low < 0.15 ≤ Medium < 0.29 ≤ High. High is about the top 10% of flights.

**Reasons:** TreeSHAP values (LightGBM `pred_contrib`) are grouped into 9 feature groups. The top 3 become plain-English text.

Final model: run `20261128-180629`, saved in `models/final/`.

## Results

All numbers are on the **2015 test weeks** (1,101,967 flights, 17.7% late), evaluated once. PR-AUC is the main metric, because only about 1 in 5 flights is late. A random model has PR-AUC ≈ 0.18 and ROC-AUC 0.50.

| Model | ROC-AUC | PR-AUC | Brier |
|---|---|---|---|
| **LightGBM + isotonic (final)** | **0.668** | **0.291** | **0.138** |
| Logistic regression baseline | 0.642 | 0.265 | 0.140 |
| Route delay-rate baseline | 0.582 | 0.223 | 0.144 |

Risk tiers on test (final model):

| Tier | Share of flights | Late rate | Share of all late flights |
|---|---|---|---|
| Low | 39.7% | 9.5% | 21.3% |
| Medium | 50.9% | 20.8% | 59.9% |
| High | 9.4% | 35.2% | 18.7% |

High-risk flights are late 2× as often as the average flight. Low-risk flights are late about half as often.

Other model types (numeric features only, isotonic calibration, `python -m delay_ahead.evaluation.compare_models`):

| Model | Train rows | ROC-AUC | PR-AUC |
|---|---|---|---|
| Random forest | 500k sample | 0.647 | 0.263 |
| Linear SVM | 500k sample | 0.641 | 0.263 |
| Neural network (MLP 64-32) | 500k sample | 0.639 | 0.254 |
| Naive Bayes | all 3.52M | 0.629 | 0.249 |

Limits:

- ROC-AUC is below the target of 0.70. Without weather and live data, schedule features alone predict delays only moderately well.
- A purged validation (train without the weeks next to validation) gives ROC-AUC 0.643. Expect real performance between 0.643 and 0.668.
- Above 0.3, the model predicts slightly too low (predicted 0.33, actual 0.37).
- Weakest slices: November and December (ROC-AUC 0.64) and AA.
- **On the real Dec 2025 – Feb 2026 AA flights in the app** (220,118 completed, 23.9% late), the 2015 model, used without retraining, gives ROC-AUC 0.605, PR-AUC 0.317, Brier 0.178. The tiers still separate: Low 14.4% late, Medium 23.5%, High 35.0%.

Full metrics, calibration bins and slices: [`reports/final/metrics.json`](reports/final/metrics.json) and [`reports/final/model_comparison.json`](reports/final/model_comparison.json).

## Chat assistant (LLM on Groq)

The "Ask assistant" chat uses the agent in `backend/delay_ahead/agent/` with `qwen/qwen3.8-27b` on Groq (settings: `agent:` in `configs/default.yaml`). The key goes in `.env` at the repo root (git-ignored). A key set in the shell takes priority.

Without a key, or when the API cannot be reached, the chat uses the rule-based replies in `api/assistant.py`. Gate announcement drafts always use the rule-based text.

Each message goes through 4 steps:

1. **Guardrail:** `guardrail()` from `api/assistant.py` refuses minutes, exact times and rebooking before the LLM runs.
2. **Route:** the LLM returns JSON with the intent, flight, airport and date words; regex backs it up.
3. **Act:** a tool in `agent/tools.py` gets the flight or airport from `api/aggregations.py`, so it shows the same numbers as the web app.
4. **Respond:** the LLM writes the reply from the tool result only. The fixed actions from `inference/actions.py` are added by code.

## Cleanup

```bash
rm -rf .venv frontend/node_modules frontend/.next          # Installed packages and build output
# Files from a retrain (keeps the model and demo files that are in git)
rm -rf data/raw/bts data/raw/flights.csv data/raw/airlines.csv data/interim/*.parquet \
       data/processed/features.parquet data/processed/encoders.joblib models/2026*
```
