# Delay Ahead

Delay Ahead predicts the risk that a scheduled U.S. domestic flight arrives **15 or more minutes late** (the DOT on-time standard). It gives each flight a **low**, **medium**, or **high** risk level.

One shared PyTorch model serves two user groups:

- **Operations planners** use a desktop dashboard that shows risk by route, airport, and time of day.
- **Gate agents** use a mobile view that shows the risk for one flight, the main reasons, and suggested actions.

Dataset: [2015 Flight Delays and Cancellations](https://www.kaggle.com/datasets/usdot/flight-delays) (U.S. DOT, CC0).

## Architecture

```
            ┌──────────────── offline (training) ────────────────┐
 Kaggle CSV → data/clean → data/split → features/build → training/train → models/*.pt
                                                    └→ models/baseline   evaluation/evaluate → reports/
            └────────────────────────────────────────────────────┘

            ┌──────────────── online (serving) ──────────────────┐
 models/*.pt → inference/predict + explain → api/main (FastAPI)
                                               ├→ apps/planner_dashboard (Streamlit, desktop)
                                               └→ apps/gate_agent       (Streamlit, mobile)
            └────────────────────────────────────────────────────┘
```

The two apps do not load the model. They send requests to the API. This makes sure that both user groups get the same answer for the same flight.

## Folder structure

```
predict-flight-delays/
├── configs/default.yaml        Settings: paths, data split, model size, risk-band limits
├── data/
│   ├── raw/                    Kaggle CSV files (not in git)
│   ├── interim/                Cleaned data (not in git)
│   └── processed/              Feature files for training (not in git)
├── models/                     Saved model checkpoints and encoders (not in git)
├── notebooks/                  Data exploration
├── reports/                    Metrics and figures
├── src/delay_ahead/            Main Python package
│   ├── config.py               Reads configs/*.yaml
│   ├── data/                   download, clean (removes leakage columns), split
│   ├── features/               Feature building and encoders
│   ├── models/                 baseline (route delay rate) and network (PyTorch)
│   ├── training/               PyTorch Dataset and training loop
│   ├── evaluation/             Metrics and model-vs-baseline comparison
│   ├── inference/              Risk scoring and reasons for a score
│   └── api/                    FastAPI app and request/response schemas
├── apps/
│   ├── planner_dashboard/      Desktop dashboard for planners
│   └── gate_agent/             Mobile view and suggested actions for gate agents
└── tests/
```

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

To download the data, you need a Kaggle account and an API token (see the [kagglehub docs](https://github.com/Kaggle/kagglehub)).

## Run

```bash
python -m delay_ahead.data.download            # 1. Get raw data
python -m delay_ahead.data.clean               # 2. Clean data and remove leakage columns
python -m delay_ahead.data.split               # 3. Sample and split by date
python -m delay_ahead.features.build           # 4. Make features
python -m delay_ahead.training.train           # 5. Train the model
python -m delay_ahead.evaluation.evaluate      # 6. Compare with the baseline

uvicorn delay_ahead.api.main:app --reload      # Start the API
streamlit run apps/planner_dashboard/app.py    # Planner dashboard
streamlit run apps/gate_agent/app.py           # Gate agent view
```

Run tests with `pytest`.

## Cleanup

```bash
rm -rf data/raw/* data/interim/* data/processed/* models/*.pt .venv
```
