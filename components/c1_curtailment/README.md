# C1 — Forecast-driven fair curtailment

Owner: KARANAYAKA J.H. · Spec: `docs/specs/c1_curtailment.md` · Decisions: `docs/scope.md`

## Layout

| Module | What |
|---|---|
| `data/raw.py`, `quality.py`, `m0.py` | M0 checks on the raw downloads |
| `data/tables.py` | reads the ingest tables (`make data`) — C1 never writes them |
| `capacity.py` | installed solar per day (anchors + output envelope) |
| `rooftop.py` | own rooftop estimate before PUCSL's series (NNLS on per-point GHI) |
| `features.py` | one row per 15-min slot: targets, weather, clear-sky, calendar, time |
| `issue.py` | rows per (issue time, slot) using only what was known then — leakage guard |
| `models/` | `Forecaster` interface, registry, baselines |
| `backtest.py`, `metrics.py`, `run.py` | walk-forward backtest, scores, `make eval` entry |
| `calibrate.py` | conformal (CQR) calibration of P10/P90; daily rolling window + adaptive option |
| `distribution.py` | P10/P50/P90 -> split normal (CRPS, scenario draws) |
| `surplus.py`, `m3.py` | surplus scenarios, `required_mw`, `curtail_prob`, must_run, event backtests, `forecast.v1` export |
| `models/learned.py`, `models/pretrained.py` | M5 plug-ins: `gbm_quantile`, `nn_quantile` (torch), `chronos2` (pretrained); torch and Chronos are the optional `neural` extra |
| `service/` | M6: `pipeline` (one issue time, backtest code), `store` (C1 tables), `jobs` (3 scheduler jobs), `api` (FastAPI), `runner` (simulated day) |
| `fleet.py`, `allocate.py`, `m4.py` | plants and their expected output, allocation methods, comparison and `allocation_plan.v1` drafts (`make fleet`, then `make eval C=c1 CONFIG=allocation`) |

Add a forecaster: one class with `@register("name")` in `models/`, then list `name` under
`forecasters:` in an `eval/configs/*.yaml`. Nothing else changes.

## Reproduce

```
make setup
make data                                   # ingest tables from the raw downloads
make eval C=c1 CONFIG=m0_data_check         # data quality report -> eval/out/m0/
make eval C=c1 CONFIG=baseline              # baseline backtest   -> eval/out/baseline/report.md
make eval C=c1 CONFIG=surplus               # M3: calibration, surplus, events -> eval/out/surplus/report.md
make fleet                                  # simulated plants
make eval C=c1 CONFIG=model_select          # M5: settings chosen before the test window
make eval C=c1 CONFIG=candidates            # M5: new forecasters vs baselines + MAIN surplus
make eval C=c1 CONFIG=ablation_forecasts    # M7: main models without weather / calendar inputs
make eval C=c1 CONFIG=allocation            # fair allocation on that surplus, delta and risk sweeps
make eval C=c1 CONFIG=allocation_m3         # the same on the M3 surplus (first M4 result)
make thesis                                 # all of the above, in order (index: eval/RESULTS.md)
make c1-service                             # M6: HTTP API on :8001 (uses config/service.yaml)
make c1-sim SPEED=60                        # M6: one simulated day (Vesak 2026) through the jobs
make test
```

Runs are logged to MLflow in `mlruns/` (SQLite). Browse: `uv run mlflow ui --backend-store-uri sqlite:///mlruns/mlflow.db`.
