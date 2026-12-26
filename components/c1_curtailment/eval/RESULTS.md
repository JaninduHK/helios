# C1 results index (M7)

Where every thesis table and figure of C1 comes from. **One command rebuilds all of them:**

```
make thesis          # data + fleet, then every config below in order (about 1.5 h on an M4 Pro)
```

Each step can also be run alone with `make eval C=c1 CONFIG=<config>`. Outputs go to
`eval/out/<config>/` (a `report.md` with every table and figure, plus one CSV per table), and each
run is logged to MLflow. Everything is driven by the YAML file in `eval/configs/`; seeds are fixed
and the test window (from `split.test_from` in `config/c1.yaml`) is never used to choose a setting.

| # | Thesis item | Config | Files in `eval/out/<config>/` |
|---|---|---|---|
| 1 | Data quality: gaps, coverage, example weeks | `m0_data_check` | `data_quality.md`, `*_missing_by_month.csv`, `week_*.png` |
| 2 | Choice of the calibration step (before the test window) | `calibration_select` | `calibration_select.csv` |
| 3 | Baseline forecasts (M2) | `baseline` | `overall.csv`, `*_by_hour.png`, `*_by_lead.png` |
| 4 | Surplus and warnings with the baseline forecasts (M3) | `surplus` | `surplus_*.csv`, `warning_levels.csv`, `event_*.png` |
| 5 | Allocation on the M3 surplus, as first reported | `allocation_m3` | `methods.csv`, `equal_safety.csv`, `tradeoff.png` |
| 6 | Choice of the learned models (before the test window) | `model_select`, `model_select_intraday` | `calibration_select.csv` |
| 7 | **Forecast comparison**, all models on the test window | `candidates` | `overall.csv`, `*_gain.csv` (CRPS change with weekly bootstrap), `*_by_hour.png`, `*_by_lead.png`, `*_by_day_kind.csv`, `*_seconds.csv` |
| 8 | **Coverage** (calibration) | `candidates` | `calibration_summary.csv`, `calibration_<target>_<mode>.csv`, `range_width_coverage.csv` |
| 9 | **Event backtests**: would C1 have flagged the known cuts? | `candidates` | `event_hits.csv`, `event_*.png`, `warning_levels.csv`, `flag_threshold_sweep.csv`, `surplus_event_days.csv` |
| 10 | Ablation: **without weather**, **without calendar** inputs | `ablation_forecasts` | `*_gain.csv` (each copy against the full model), `*_by_day_kind.csv` |
| 11 | **Allocation comparison** (main surplus) | `allocation` | `methods.csv`, `fairness_ratio.png`, `equal_safety.csv`, `equal_safety.png`, `equal_safety_bootstrap.csv` |
| 12 | **Fairness against revenue** trade-off, and the ablation **different δ** | `allocation` | `delta_sweep.csv`, `tradeoff.png` |
| 13 | Ablation: **different risk levels** | `allocation` | `risk_levels.csv`, `risk_levels.png` |
| 14 | Sensitivity: rooftop-heavy fleet, part of the solar under control | `allocation` | `sensitivity_fleet.csv`, `sensitivity_controllable.csv`, `controllable_share.png`, `controllable_share.csv` |
| 15 | Slots where the cut exceeds all forecast solar | `allocation` | `shortfall_slots.csv`, `infeasible_days.csv` |
| 16 | Example plan and plain-language notices (Vesak 2026) | `allocation` | `report.md` (last section), `explanations.md` |

Not part of `make thesis`: the 24-hour simulated service day (M6), run with `make c1-sim`
(start, length and speed can be changed; see the C1 README).

Decisions behind these settings, and the results in words: `docs/scope.md` (§5 allocation, §8
warnings, §9 learned forecasters, §10 ablations).
