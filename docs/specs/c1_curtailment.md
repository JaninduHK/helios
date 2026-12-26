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
| `models` | `Forecaster` protocol: `fit(train: DataFrame) -> None`, `predict_quantiles(X: DataFrame, quantiles: list[float]) -> DataFrame`, `name`, `params`. Implementations registered by name and chosen in config. Must include baselines: persistence, smart persistence (clear-sky scaled), and PUCSL day-ahead schedule. Experimental models are plug-ins; none is fixed in code. A method that reads the past series itself (pretrained models) gets it through `issue.History`, which applies the same cutoffs as the issue frames. Plug-ins so far (M5): `gbm_quantile` (boosted quantile trees), `nn_quantile` (small quantile network), `chronos2` (pretrained, no training). Their settings are chosen on the six months before the test window (`model_select`). |
| `calibrate` | Split-conformal (or conformalised quantile) calibration on a held-out calibration window; returns adjusted P10/P90 and a coverage report. Implemented as CQR per tail and per hour (intraday: hour × lead band 0–1 h, 1–2 h, 2–4 h); config chooses a fixed window before each month or a daily rolling window of out-of-sample errors, optionally with adaptive conformal inference (`aci_gamma`) for drift. |
| `surplus` | For each slot: scenarios from calibrated quantiles (≥ 100), `surplus = solar + must_run − demand + margin`; `required_mw` at `risk_level`; `curtail_prob = P(surplus > 0)`. Day-ahead scenarios are whole-day paths (AR(1) between slots), published for C4 as `forecast_scenarios.v1`. `must_run` from config per season until plant limits are known. |
| `allocate` | LP (Pyomo + HiGHS). Decision `r_p,t` = reduction share of plant p. Minimise Σ w_p · lost_revenue_p subject to Σ avail_p,t · r_p,t ≥ required_t (avail = expected output, not rated power); 0 ≤ r ≤ r_max_p; fairness: lost-revenue share of each plant within ±δ of its capacity share (δ in config, as absolute share points or relative to the plant's own share), or a Jain's-index floor as an alternative constraint. `lp_fair_scenario` minimises the average lost revenue over the day-ahead paths instead, and its limits must cut enough in `risk_level` of the paths. Baselines: equal-percentage, pro-rata, revenue-weighted, full shutdown (largest plants first, as today). A cut larger than all controllable solar gives a best-effort plan with `insufficient: true` and `shortfall_mw`. Output `limit_pct = 100·(1 − r)·avail / cap`, rounded down to a whole percent: limits are **% of rated power**, as in SunSpec WMaxLimPct and C4's export limit. |
| `fleet` | Load real plants, else the simulated `plants` table written by `make fleet` (`sim/fleet`). |
| `service` | FastAPI (`service/api.py`): `POST /run/forecast`, `POST /run/plan`, `POST /run/replan`, `GET /health`, `GET /forecasts` (`forecast.v1`), `GET /plans/latest?day=`, `GET /plans/{id}` (`allocation_plan.v1`), `GET /notices` (`notice.v1`). Runs the main experiment config (`config/service.yaml` → `candidates`) for one issue time with the backtest code (`service/pipeline.py`); models refit monthly. Writes C1's tables `forecasts`, `curtailment_plans`, `allocations`, `notices` (`service/store.py`; SQLite until K3, `HELIOS_DB_URL` for PostgreSQL). Day-ahead covers the next local day (not 36 h). Intraday replan changes a slot only if the cut its current limits give (on the new forecast) differs from the newly needed cut by more than `replan.min_change_pct` (5) % of fleet capacity; comparing single plants' limits instead replanned every slot every 15 min, because the LP can share the same cut in many ways; a new plan supersedes the older ones of that day. Every job is idempotent. Until P4 exists, `service/runner.py` (`make c1-sim`) drives the jobs on the simulated clock. |
| `eval` | Walk-forward backtest over the test window, issuing day-ahead at 18:00 and intraday every 15 min. |

## Configuration (example `eval/configs/baseline.yaml`)

```yaml
data: {start: 2024-01-01, end: 2026-11-25, test_from: 2026-04-01, calib_days: 60, refit: monthly}  # scope.md §3
forecasters: [smart_persistence, persistence, hist_avg, pucsl_dayahead]   # compared side by side
quantiles: [0.1, 0.5, 0.9]
risk_level: 0.9
allocation: {method: lp_fair_scenario, delta: 0.1, delta_mode: relative}  # scope.md §5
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
| Jain's fairness index | Over plants' lost-revenue share / capacity share; also over % of own energy lost |
| Worst-off plant | Largest loss, % of own energy and LKR per kW |
| Equal-safety comparison | Lost revenue and MWh after scaling each method's cut to the same not-covered share |
| Revenue loss | Total and per-plant LKR vs equal-% and full shutdown |

Compared against: full shutdown, equal-percentage curtailment, PUCSL day-ahead schedule as forecast.

## Acceptance criteria

- [ ] `make eval C=c1 CONFIG=baseline` reproduces a metrics table and plots from a clean checkout with the fixture or downloaded data.
- [ ] Adding a new forecaster requires only a new class + config entry (test registers a dummy).
- [ ] LP property tests (hypothesis): reduction always met when feasible; limits within [0, 100]; a cut that is not possible gives a best-effort plan that is always flagged `insufficient` with the missing MW (owner, 2026-12-19; was: refuse).
- [ ] Coverage report shows the calibrated interval reaches 80 % ± 3 % on the calibration window.
- [ ] Plans written to the DB validate against `allocation_plan.v1`.

## Out of scope

Network power-flow models; real-time frequency control.
