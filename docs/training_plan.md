# Model Training Plan

## 1. Task

- **Input:** one scheduled flight (data that is known before departure).
- **Label:** `IS_DELAYED = 1` if `ARRIVAL_DELAY >= 15` minutes, else `0`.
- **Output:** delay probability (0–1), then a risk band: low / medium / high.
- **Type:** binary classification. About 1 in 5 flights is delayed (do a check in the data exploration step), so the classes are not balanced (PRD: 18.9%).

## 2. Data preparation

### 2.1 Files
`flights.csv` (5.8M rows), `airlines.csv`, `airports.csv`. Read them with Polars and save them as Parquet. Join airline and airport names for display only (not as features).

### 2.2 Known data problem: October airport codes
In October 2015, `ORIGIN_AIRPORT` and `DESTINATION_AIRPORT` contain 5-digit numeric IDs, not 3-letter codes (for example `10397`, not `ATL`).
- **Fix:** map the IDs to codes with the BTS `L_AIRPORT_ID` lookup table.
- **If this is not possible:** remove October.

### 2.3 Leakage columns to remove
"Leakage" means that the model sees data that is known only after the flight. With leakage, test scores look good, but the model fails in real use.

Remove these columns: `DEPARTURE_TIME`, `DEPARTURE_DELAY`, `TAXI_OUT`, `WHEELS_OFF`, `ELAPSED_TIME`, `AIR_TIME`, `WHEELS_ON`, `TAXI_IN`, `ARRIVAL_TIME`, `AIR_SYSTEM_DELAY`, `SECURITY_DELAY`, `AIRLINE_DELAY`, `LATE_AIRCRAFT_DELAY`, `WEATHER_DELAY`, `CANCELLED`, `CANCELLATION_REASON`, `DIVERTED` (the last 3 after the filter in 2.4).
Use `ARRIVAL_DELAY` only to make the label. Then remove it.

### 2.4 Rows to remove
Remove cancelled and diverted flights (about 2% of rows) before training. They have no arrival delay. But count them in the schedule features (congestion, aircraft legs), because they were in the published schedule.

### 2.5 Split: week blocks, not months
The first config split (train Jan–Sep, test Nov–Dec) has a problem. The model never sees November or December in training, so it cannot learn holiday-season patterns. Also, month values that the model did not see in training have no useful meaning for it.

**Plan:** number each week of 2015. Then put each week into one set by its week number:

| Week number mod 5 | Set | Share |
|---|---|---|
| 0, 1, 2 | train | 60% |
| 3 | validation | 20% |
| 4 | test | 20% |

- Each set gets weeks from all seasons.
- Each week stays in one set. This prevents leakage from flights on the same day (for example, one storm that delays many flights).

### 2.6 Sampling
- Make all features on the **full** data first, and sample after that. If you sample first, the features that use the same aircraft's other flights break.
- **During development:** use a 10% stratified sample (same mix of month, airline, and delay rate) for fast runs.
- **Final run:** use all rows. LightGBM can train on about 3.4M rows on a laptop CPU in a few minutes.

## 3. Features

All features must be known **days before departure**, because planners make their decisions days or weeks ahead.

| Group | Features | Encoding |
|---|---|---|
| Who | airline | categorical |
| Where | origin, destination, route (origin–destination) | categorical |
| When | month, day of week, departure hour, arrival hour | number |
| When (cyclic) | day of year, departure time of day | sin / cos |
| Holidays | days to and since the nearest U.S. federal holiday | number (capped at 7 days; a longer cap lets the model identify exact 2015 dates) |
| Flight | distance, scheduled flight time | number |
| Aircraft chain | this aircraft's flight number of the day (1st, 2nd, …) | number |
| Congestion | scheduled departures at the origin airport in that hour; scheduled arrivals at the destination in that hour; each count ÷ that airport's 90th-percentile hourly count | number |
| Schedule padding | scheduled time − the route's median scheduled time | number |
| History | route delay rate, airport delay rate, airline delay rate (from **train weeks only**, out-of-fold for train rows) | number |

Definitions:
- **Categorical:** LightGBM uses these columns directly as categories. They do not need one-hot encoding.
- **sin / cos:** cyclic encoding. It shows the model that day 365 is near day 1. Trees do not need it, but the PRD asks for it, and it costs little.
- **Out-of-fold target encoding:** for each train row, calculate a delay rate only from the other train weeks. If you calculate it from the same rows, the feature contains the label.

Notes:
- Fit all category lists and delay rates on the train set only. Save them in `models/` with the model.
- Do not use `FLIGHT_NUMBER` or `TAIL_NUMBER` as direct features. They have too many values, and the model will memorize them.
- **Do not use ground time between an aircraft's flights.** `TAIL_NUMBER` is the aircraft that actually flew. On bad days, airlines swap aircraft, so the chain of flights breaks. Flights with a broken chain were 65% delayed (normal: 19%). With this feature, validation PR-AUC was 0.359; without it, 0.294. The difference is leakage.
- Times in the data are local, in `HHMM` format. Convert them to minutes. Make sure that flights that cross midnight have correct times.
- Unknown categories at prediction time (for example a new airport) go to one "unknown" category.

## 4. Baselines

1. **Naive baseline** (the benchmark in the proposal): for each route, use the route's delay rate in the train weeks. If a route has fewer than 50 flights, use the origin airport's rate.
2. **Linear baseline:** logistic regression with class weights, on the same features. Calibrate it (Platt scaling) because class weights change the probabilities.

Score both baselines with the same metrics and the same test weeks as the model.

## 5. Model

`models/gbdt.py`: LightGBM, `objective="binary"`. LightGBM is a gradient boosted trees library: it adds many small decision trees one at a time, and each new tree fixes the errors of the trees before it.

Why LightGBM (decided 2026-11-26): the data is a table of categories and numbers, the signal is weak (no weather in the base data), training on millions of rows is fast on a CPU, and the SHAP values for each flight are exact and fast (see section 10).

## 6. Training

| Setting | Start value |
|---|---|
| `learning_rate` | 0.05 |
| `num_leaves` | 63 |
| `min_child_samples` | 100 |
| `feature_fraction` | 0.8 |
| `bagging_fraction` / `bagging_freq` | 0.8 / 1 |
| `lambda_l2` | 1.0 |
| `cat_smooth` (for the route category) | 10 |
| Trees | Max 3000, early stopping after 100 trees with no improvement in validation PR-AUC |
| Class weights | None (no `is_unbalance`, no `scale_pos_weight`) |
| Seed | 42 |

Definitions:
- **PR-AUC:** area under the precision–recall curve. It is a good score when one class is much smaller than the other.
- **Early stopping:** stop adding trees when the validation score does not improve. Then keep the best number of trees.

**Why no class weights:** class weights change the predicted probabilities. The risk tiers need probabilities that are true (calibrated). Calibrated means that, of all flights that get a score of 0.3, about 30% are actually delayed. Handle the class imbalance with the tier thresholds (section 8).

**Calibration:** after training, make a reliability plot on the validation set. If the predicted rates do not match the actual rates, fit isotonic regression on the validation scores and apply it to all predictions. Do this before you set the tier thresholds.

Each run saves these items:
- `models/<run_id>/`: the LightGBM model (`model.txt`), the category lists and delay rates, the calibrator (if used), and a copy of the config.
- `reports/<run_id>/metrics.json`: validation metrics and the best number of trees.

## 7. Tuning

Do a small grid search on the **validation set only**:
- `num_leaves`: 31, 63, 127
- `min_child_samples`: 50, 200
- `feature_fraction`: 0.7, 0.9
- `learning_rate`: 0.05, 0.1

That is 24 runs on the 10% sample. Then train the best setup again on all train weeks.

## 8. Risk bands

Start with the PRD defaults: Low < 25%, Medium 25–54%, High ≥ 55%. Then check them on the **validation set** with these rules, and freeze the final values in `configs/default.yaml`:
- **High:** the lowest threshold where precision ≥ 50%. When a flight is marked "high", at least half of these flights are actually late.
- **Low:** the highest threshold where the actual delay rate stays below 10%.
- **Medium:** all flights between the two thresholds.

Talk about these targets with the team. The best targets depend on the cost of a false alarm (an extra crew that is not needed) and the cost of a missed delay (missed connections).

**Result (2026-11-28, run `20261128-123533`):** after calibration, almost no flights score ≥ 0.55, and the 50% precision rule gives a High tier of only 0.3% of flights. The team chose a fixed High share instead: **Low < 0.15 ≤ Medium < 0.33 ≤ High**. On validation:

| Tier | Share of flights | Actual delay rate | Share of all late flights (recall) |
|---|---|---|---|
| Low | 40.3% | 10.6% | 23.0% |
| Medium | 54.6% | 22.6% | 66.5% |
| High | 5.1% | 38.1% | 10.4% |

High flights are late at 2× the average rate (18.6%). 62% of High flags are on time, so present High as "elevated risk", not "will be late".

**Update (2026-11-28, final run `20261128-180629`):** the final model gives fewer high scores, so High at 0.33 was only 3.4% of flights (recall 6.7%). The team moved High to the top ~10%: **Low < 0.15 ≤ Medium < 0.29 ≤ High**. Isotonic calibration has few distinct scores, so the share is not exact.

| Tier | Val share | Val delay rate | Val recall | Test share | Test delay rate | Test recall |
|---|---|---|---|---|---|---|
| Low | 35.5% | 10.4% | 20.0% | 39.7% | 9.5% | 21.3% |
| Medium | 52.4% | 20.9% | 59.1% | 50.9% | 20.8% | 59.9% |
| High | 12.0% | 32.4% | 21.0% | 9.4% | 35.2% | 18.7% |

## 9. Evaluation (test set, use one time only)

Do not look at the test weeks until the model, features, and thresholds are final.

1. **Model vs. baselines:** PR-AUC, ROC-AUC, precision, recall, and F1, and precision at the same recall. This is the "accurate delay flags" outcome in the proposal. PRD target: ROC-AUC > 0.70–0.75.
2. **Tiers:** how many flights are in each tier, and the actual delay rate in each tier. The rate must go up from Low to Medium to High (PRD §5).
3. **Calibration:** a reliability plot (predicted rate vs. actual rate in 10 bins) and the Brier score (mean squared error of the probabilities).
4. **Slices:** metrics for each airline, the top 20 airports, each hour of the day, and each month. These show where the model is weak.

Write the results to `reports/final/`.

## 10. Reasons for a score (gate agent view)

Gate agents need the top 3 reasons for a risk tier (PRD §3, View B). `inference/explain.py`:
1. Get the SHAP value of each feature for the flight. Use `model.predict(X, pred_contrib=True)`. This gives the same TreeSHAP values as `shap.TreeExplainer`, with no extra step, and it is fast enough for the 500 ms limit. Use the `shap` library for the summary plots in the report.
2. Add the values together for each feature group in section 3 (for example, departure hour and its sin/cos become one "time of day" reason).
3. Take the 3 groups with the largest positive values. Convert each one to plain-English text with a template, for example "Evening departure (7:15 PM) at a busy hour for ORD".

Note: SHAP values from LightGBM are in log-odds (the model's internal score scale), not in percent. To show "+0.18" as in the PRD sample response, convert them to probability change, or show only the order of the reasons.

## 11. Steps and checks

| # | Step | Done when |
|---|---|---|
| 1 | Data exploration notebook | Label rate, missing values, and the October codes problem are documented |
| 2 | `clean.py` | `tests/test_clean.py` passes: no leakage columns, no cancelled or diverted rows |
| 3 | `split.py` | No week is in more than one set; each set has all 12 months |
| 4 | `features/` | Encoders fit on train only; no NaN in the feature files |
| 5 | `baseline.py` | Naive and logistic regression baseline metrics on validation are saved |
| 6 | `gbdt.py` + `train.py` | v1 runs on the 10% sample; validation PR-AUC is higher than both baselines |
| 7 | Tuning | Best setup is chosen and trained on all data |
| 8 | Risk bands | Thresholds are frozen in config |
| 9 | Test evaluation | `reports/final/` is written; the model beats the baseline |
| 10 | `explain.py` | Top 3 reasons are shown for any flight in less than 500 ms |

## Out of scope (v2)

Per the PRD, these items are not in the MVP: weather data, live flight data, and same-day features for gate agents (for example the actual delay of the aircraft's previous flight).
