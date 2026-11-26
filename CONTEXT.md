# Project Context

Course project (4675 Prog. for Bus. App). Team: Flight J2-AGNO.
Source of truth for requirements: `delay_ahead_prd.md`. Original proposal: `Milestone 1 - AI Project Proposal.md`. Training plan: `docs/training_plan.md`.

## Goal
Predict if a flight arrives 15+ minutes late (`IS_DELAYED`, ~18.9% positive). Output a probability, a risk tier (Low < 0.25 ≤ Medium < 0.55 ≤ High, tuned on validation), the top 3 plain-English drivers, and rule-based actions. One model, one API, one web app with two role views.

## Key decisions
- **Backend:** Python package `delay_ahead` (`src/` layout). Polars + Parquet for data. FastAPI under `/api/v1` with the 4 endpoints from PRD §4.4.
- **Frontend:** Next.js 16 + Tailwind in `frontend/` (chosen over Streamlit on 2026-11-26). Routes: `/` role switcher, `/planner`, `/gate`. The gate view is max 430 px wide. Next.js 16 has breaking changes; read `frontend/node_modules/next/dist/docs/` before you write frontend code.
- **Serving data:** `inference/batch_score.py` scores held-out flights into Parquet/SQLite. The dashboard and flights endpoints read these files; only `/predict` runs the model live.
- **Action playbook:** in the backend (`inference/actions.py`), because the API returns `recommended_actions`.
- **Leakage rule:** Only pre-departure schedule data (PRD §4.2). Remove all post-flight columns plus `CANCELLED`, `DIVERTED`, `CANCELLATION_REASON` after the filter. Test in `tests/test_clean.py`.
- **Split:** Week blocks (week number mod 5: 0–2 train, 3 val, 4 test). This is the PRD's "temporal split on held-out dates", but every season is in every set. A month split was rejected: the model would never see Nov–Dec.
- **October data:** Numeric airport IDs; map with the DOT `L_AIRPORT_ID` crosswalk, or flag/exclude.
- **Live gate-agent features** (prior-leg actual delay): out of scope. PRD says "strictly pre-departure schedule data", and live feeds are v2.
- **Weather:** not used (decided 2026-11-26), because the PRD puts it in v2. For v2, use the IEM ASOS archive (hourly airport weather by airport code). Observed weather is leakage for planners; use archived forecasts, or make weather an optional input.
- **Model:** LightGBM, no class weights, isotonic calibration if needed.
- **Explainability:** TreeSHAP via LightGBM `pred_contrib=True`, grouped by feature group, top 3 mapped to plain-English text.

## Status
- 2026-11-26: Skeleton made. Backend modules are docstring stubs. Frontend components are placeholders; `npm run build` passes.
- 2026-11-26: Production model is LightGBM (user decision; matches PRD). PyTorch removed.

## Open questions
- Risk-tier limits need team agreement after validation.
- Cancelled/diverted flights are removed (PRD agrees); document this in the report.
