# Spec — C1 Forecast-driven fair curtailment

Owner: KARANAYAKA J.H. (IT23558250) · Folder: `components/c1_curtailment/`

## Purpose

Predict surplus solar generation on low-demand days and allocate a proportional, fair,
revenue-aware reduction to each plant, without requiring a detailed network model.

## Research question and novelty

How can uncertain national-level forecasts be turned into fair, revenue-aware proportional limits
for both ground-mounted and rooftop plants? Existing schemes focus on grid safety, on/off control or
distribution-network optimal power flow.

## Inputs and outputs

| Direction | What | Where |
|---|---|---|
| in | 15-min dispatch by source (actual, day-ahead) | `dispatch` |
| in | Weather forecasts by lead time; actual weather | `weather_forecast`, `weather_actual` |
| in | Calendar features | `calendar` |
| in | Plant register (capacity, type, tariff, location, has_battery) | `plants` (or `sim/fleet`) |
| out | Solar and demand forecasts P10/P50/P90 per slot | `forecasts` |
| out | Plans, per-plant limits, notices | `curtailment_plans`, `allocations`, `notices` |
| out | Forecast messages for C4 | schema `forecast.v1` |

## Modules

| Module | Spec |
|---|---|
| `features` | Build one row per 15-min slot: demand = sum of all sources incl. rooftop estimate (BESS sign as given; charging reduces), grid demand = demand − rooftop, solar totals, weather forecast features by point and lead (`previous_day0`, `previous_day1`), clear-sky GHI and solar elevation (pvlib), calendar (weekday, holiday, Poya, adjacent), hour and day-of-year as sin/cos. Targets normalised by installed capacity at that date. |
| `models` | `Forecaster` protocol: `fit(train: DataFrame) -> None`, `predict_quantiles(X: DataFrame, quantiles: list[float]) -> DataFrame`, `name`, `params`. Implementations registered by name and chosen in config. Must include baselines: persistence, smart persistence (clear-sky scaled), and PUCSL day-ahead schedule. Experimental models are plug-ins; none is fixed in code. |
| `calibrate` | Split-conformal (or conformalised quantile) calibration on a held-out calibration window; returns adjusted P10/P90 and a coverage report. |
| `surplus` | For each slot: scenarios from calibrated quantiles (≥ 100), `surplus = solar + must_run − demand − margin`; `required_mw` at `risk_level`; `curtail_prob = P(surplus > 0)`. `must_run` from config per season until plant limits are known. |
| `allocate` | LP (Pyomo + HiGHS). Decision `r_p,t` = reduction share of plant p. Minimise Σ w_p · lost_revenue_p subject to Σ cap_p · r_p,t ≥ required_t; 0 ≤ r ≤ r_max_p; fairness: lost-revenue share of each plant within ±δ of its capacity share (δ in config), or a Jain's-index floor as an alternative constraint. Baselines: equal-percentage, full shutdown (largest plants first, as today). Output `limit_pct = 100·(1 − r)`. |
| `fleet` | Load real plants, else build the simulated fleet from `sim/fleet`. |
| `service` | FastAPI: `POST /run/forecast`, `POST /run/plan`, `GET /health`. Writes outputs to the DB. |
| `eval` | Walk-forward backtest over the test window, issuing day-ahead at 18:00 and intraday every 15 min. |

## Configuration (example `eval/configs/baseline.yaml`)

```yaml
data: {start: 2024-01-01, end: 2026-11-30, test_from: 2026-06-01, calib_days: 60}
forecaster: smart_persistence
quantiles: [0.1, 0.5, 0.9]
risk_level: 0.9
allocation: {method: lp_fair, delta: 0.05}
seed: 42
```

## Evaluation (thesis tables)

| Metric | Definition |
|---|---|
| nMAE, nRMSE | P50 error as % of capacity, by lead time and season |
| Skill score | 1 − error / error(smart persistence) |
| Pinball loss, CRPS | Quality of the full predictive distribution |
| Coverage | Share of actuals inside P10–P90 (target 80 %) |
| Safety-margin violations | Slots where the real surplus exceeded the planned reduction |
| Jain's fairness index | Over plants' lost-revenue shares |
| Revenue loss | Total and per-plant LKR vs equal-% and full shutdown |

Compared against: full shutdown, equal-percentage curtailment, PUCSL day-ahead schedule as forecast.

## Acceptance criteria

- [ ] `make eval C=c1 CONFIG=baseline` reproduces a metrics table and plots from a clean checkout with the fixture or downloaded data.
- [ ] Adding a new forecaster requires only a new class + config entry (test registers a dummy).
- [ ] LP property tests (hypothesis): reduction always met when feasible; limits within [0, 100]; infeasible input returns a clear error, never a partial plan.
- [ ] Coverage report shows the calibrated interval reaches 80 % ± 3 % on the calibration window.
- [ ] Plans written to the DB validate against `allocation_plan.v1`.

## Out of scope

Network power-flow models; real-time frequency control.
