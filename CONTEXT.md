# Project Context

Course project (4675 Prog. for Bus. App). Team: Flight J2-AGNO.
Source of truth for requirements: `delay_ahead_prd.md`. Original proposal: `Milestone 1 - AI Project Proposal.md`. Training plan: `docs/training_plan.md`.

## Goal
Predict if a flight arrives 15+ minutes late (`IS_DELAYED`, ~18.9% positive). Output a probability, a risk tier (Low < 0.15 ≤ Medium < 0.33 ≤ High, frozen on validation), the top 3 plain-English drivers, and rule-based actions. One model, one API, one web app with two role views.

## Key decisions
- **Backend:** Python package `delay_ahead` (`src/` layout). Polars + Parquet for data. FastAPI under `/api/v1` with the 4 endpoints from PRD §4.4.
- **Frontend:** Next.js 16 + Tailwind in `frontend/` (chosen over Streamlit on 2026-11-26). Routes: `/planner`, `/planner/what-if`, `/gate` (`/` redirects to `/planner`); roles switch from the sidebar profile button. Both views are desktop (decided 2026-11-29; gate agents work at podium computers), so the PRD's 375–430 px mobile requirement no longer applies. Next.js 16 has breaking changes; read `frontend/node_modules/next/dist/docs/` before you write frontend code.
- **Serving data:** `inference/batch_score.py` scores held-out flights into Parquet/SQLite. The dashboard and flights endpoints read these files; only `/predict` runs the model live.
- **Action playbook:** in the backend (`inference/actions.py`), because the API returns `recommended_actions`.
- **Leakage rule:** Only pre-departure schedule data (PRD §4.2). Remove all post-flight columns plus `CANCELLED`, `DIVERTED`, `CANCELLATION_REASON` after the filter. Test in `tests/test_clean.py`.
- **Split:** Week blocks (week number mod 5: 0–2 train, 3 val, 4 test). This is the PRD's "temporal split on held-out dates", but every season is in every set. A month split was rejected: the model would never see Nov–Dec.
- **Live gate-agent features** (prior-leg actual delay): out of scope. PRD says "strictly pre-departure schedule data", and live feeds are v2.
- **Weather:** not used (decided 2026-11-26), because the PRD puts it in v2. For v2, use the IEM ASOS archive (hourly airport weather by airport code). Observed weather is leakage for planners; use archived forecasts, or make weather an optional input.
- **October mapping:** learned from Sep/Nov flights with same airline + flight number + distance, with other-end consistency voting. 305/307 IDs mapped (all ≥97% agreement, one-to-one); all 305 confirmed against `data/L_AIRPORT_ID.csv` (DOT ID → "City, ST: Name"). The other 2 (10577 BGM, 10666 BLI) are mapped by the lookup's city + state. 0 rows dropped. The lookup file has one Latin-1 byte; read it with `encoding="utf8-lossy"`.
- **GROUND_TIME removed (leakage):** tail numbers are actual aircraft; swaps break the chain on bad days (65% vs 19% delay rate). LEG_NUMBER kept (PRD asks for it; adds ~0.006 ROC-AUC). Holiday cap: see the next lines (now 7 days).
- **Airport × month delay rates rejected (2026-11-28):** target-encoded origin/dest × month rates lowered val ROC-AUC 0.6573 → 0.6545 and PR-AUC 0.2923 → 0.2916 (run `20261128-140403`). Alone, the feature has ROC-AUC 0.577 on train but 0.542 on val (worse than the all-year airport rate). Reasons: one year of data gives specific storms, not climatology; storms span adjacent weeks, so out-of-fold train rates leak more than val rates. For climatology, use multi-year NOAA monthly normals by airport.
- **Holiday cap memorizes dates (2026-11-28):** with a 30-day cap, (days to, days since, month) identifies each date. Purged test (train without fold 2, the weeks next to val; rates refit): cap 30 − cap 7 ROC-AUC is +0.0102 normal but −0.0045 purged. Normal val is too high by about 0.015. Cap set to 7. Purged validation is `train.py --purge`. Script: scratchpad `purged_cap.py` (not in repo).
- **Airline × airport rates and hub features: no gain (2026-11-28):** runs B/C/D (`20261128-142345/-142800/-143238`) are 0.0014–0.0035 below run A, within run-to-run noise (about ±0.003, from `feature_fraction`). Removed from code. `train.py --drop` leaves features out. Experiment log: https://claude.ai/artifact/C4SspMPaXm6XDjCaX9UokZ
- **Congestion ratio and schedule padding kept (2026-11-28):** `ORIGIN/DEST_CONGESTION_RATIO` (hourly count ÷ airport's 90th percentile) and `SCHEDULE_PADDING` (scheduled time − route median). Purged val ROC-AUC 0.6434 vs 3 baseline seeds 0.6392–0.6413.
- **Tuning (2026-11-28):** 25-setting grid on purged 10% sample, no winner beyond noise (PR-AUC 0.2556–0.2598); `feature_fraction` 0.7 no better on full data. Settings unchanged. Script: scratchpad `tune.py` (not in repo).
- **Calibration:** raw LightGBM is overconfident above 0.3 (says 0.44, actual 0.34). Isotonic fit on val fixes it.
- **Model:** LightGBM, no class weights, isotonic calibration if needed.
- **Risk tiers (2026-11-28):** Low < 0.15 ≤ Medium < 0.33 ≤ High. PRD 0.55 gives ~0% High after calibration. Val: High 5.1% of flights, 38.1% late (2× average), recall 10.4%; Low 40.3%, 10.6% late. Label High as "elevated risk".
- **Chatbot agent (2026-11-29):** `src/delay_ahead/agent/`, local Ollama `llama3.2:3b` through the `openai` client. Steps: guardrail (`api/assistant.guardrail`), then route (LLM JSON + regex), then act (tools over `api/aggregations.py`), then respond (LLM, tool result only). For the 3B model: tool turns get no chat history, numbers are pre-formatted as %, raw SHAP impacts are hidden, not-found suggestions are capped at 3, and the fixed actions are appended by code. Standalone for now (user decision); `/assistant` stays rule-based. Roles `gate`/`planner`, demo today = `REPLAY_DATE`.
- **Explainability:** TreeSHAP via LightGBM `pred_contrib=True`, grouped by feature group, top 3 mapped to plain-English text.

## Status
- 2026-11-26: Skeleton made. Backend modules are docstring stubs. Frontend components are placeholders; `npm run build` passes.
- 2026-11-26: Production model is LightGBM (user decision; matches PRD). PyTorch removed.
- 2026-11-26: Pipeline steps 1–8 implemented and run (download → clean → split → features → train). Run `models/20261128-123533` (full data, no GROUND_TIME, all 307 October IDs): val ROC-AUC 0.657, PR-AUC 0.294 vs logistic 0.644/0.280 and route baseline 0.589/0.236. Below PRD target 0.70.
- 2026-11-28: Final model is `models/20261128-123533`. Run `20261128-140403` (25 features) is an old experiment; do not use it.
- 2026-11-28: Test evaluation done one time (was `reports/final/metrics.json`, now copied to `reports/final-20261128-123533/`; 1.10M flights, 17.7% late). ROC-AUC / PR-AUC: LightGBM 0.663 / 0.288, logistic 0.643 / 0.267, route baseline 0.582 / 0.223. Tiers: High 4.6% of flights, 39.1% late, recall 10.2%; Low 42.6%, 10.1% late. Calibration holds on test. Weakest slices: December (0.630), AA (0.614). Do not tune on test after this.
- 2026-11-28: **Final model is now `models/20261128-180629`** (26 features, holiday cap 7, congestion ratio + schedule padding), replacing run A. Test (`reports/final/metrics.json`): ROC-AUC 0.6675, PR-AUC 0.2908, Brier 0.1379. Tiers (High cutoff moved from 0.33 to 0.29 = top ~10%, user decision): test Low 39.7% at 9.5% late, Medium 50.9% at 20.8%, High 9.4% at 35.2% (recall 18.7%). Purged val 0.643, so the realistic range is 0.643–0.668. Model predicts too low above 0.3 on test (0.33 vs 0.37). Test weeks have now been used twice; no decision used test results.
- 2026-11-28: Final model is copied to `models/final/` and committed (19 MB, plain git, no LFS; `.gitignore` excepts only this folder). Its `config.yaml` is the current config (High 0.29), not the run's copy (0.33). The app should load from `models/final/`. Move to a bucket or model registry if retraining becomes regular or the model passes ~50 MB.
- 2026-11-29: Web app built from the v7 design (`feature/delay-ahead-app`): Next.js screens for both roles, API routes in `api/` (+ `/meta`, `/assistant`), `inference/actions.py` playbooks, `inference/explain.py` plain-English reasons. The API runs on `SampleScorer` (66 sample flights, probabilities on the calibrated scale, tiers from `models/final/config.yaml`) until the real model is wired in.
- 2026-11-29: LLM chatbot agent added on branch `chatbot` (standalone + terminal tester `python -m delay_ahead.agent.cli`); tested live with Ollama.
- **Next:** batch_score, `ModelScorer` in `api/scoring.py` (load `models/final`, SHAP grouped into `explain.COLUMNS`), point `aggregations.load_flights()` at the scored file.

## Open questions
- Cancelled/diverted flights are removed (PRD agrees); document this in the report.
