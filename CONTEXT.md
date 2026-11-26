# Project Context

Course project (4675 Prog. for Bus. App, Milestone 1 proposal is in the root). Team: Flight J2-AGNO.

## Goal
Predict if a flight arrives 15+ minutes late. Output a risk level: low / medium / high. Two interfaces (planner dashboard, gate agent mobile view) share one model through one API.

## Key decisions
- **Language:** Python, because the model uses PyTorch.
- **Layout:** `src/` layout package `delay_ahead`, installed with `pip install -e .`.
- **Leakage rule:** Remove all columns recorded after the flight (actual times, `ARRIVAL_DELAY` except to make the label, delay-cause columns, `TAXI_*`, `WHEELS_*`, `ELAPSED_TIME`, `AIR_TIME`). Test for this in `tests/test_clean.py`.
- **Split:** By month (train Jan–Sep, val Oct, test Nov–Dec), not random. A random split lets the model see future flights.
- **Cancelled / diverted flights:** Remove them (no arrival delay value). This is an open question for the team.
- **Baseline:** Each route's past delay rate, computed from the training set only. The proposal says the model must do better than this baseline on precision and recall.
- **Risk bands:** Probability limits in `configs/default.yaml` (`risk_bands`). Tune them on the validation set.
- **Serving:** FastAPI (`src/delay_ahead/api`). Both Streamlit apps call the API and do not load the model.
- **Gate agent "mobile alert":** At the moment, this is a mobile-friendly Streamlit page. Real push alerts are out of scope.

## Status
- 2026-11-26: Folder skeleton made. All modules are stubs (docstring only).

## Open questions
- Use prior-leg delay of the same aircraft (`TAIL_NUMBER`) as a feature? It shows knock-on delays, but it is only known at prediction time for gate agents (hours before), not for planners (days before). It may need two feature sets.
- Sample size (`sample_fraction`) for the 5.8M rows.
