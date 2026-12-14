# Spec — C4 Smart battery scheduling

Owner: ATHURALIYA R K (IT23549036) · Folder: `components/c4_battery/`
Seed: `seed/c4_battery/` (simulator, LP scheduler with Pyomo + HiGHS, strategies; tested).

## Purpose

Decide when a solar-plus-battery owner's battery charges, discharges or waits, so energy above the
export limit during curtailment is stored and sold in the higher-paid evening window, maximising income.

## Research question and novelty

Battery scheduling designed for Sri Lanka's 2026 feed-in tariffs and uncertain weekend/holiday
curtailment, using curtailment notices to keep storage free in advance — which existing time-of-use
battery studies do not consider.

## Rules from PUCSL (August 2026) used as constraints

- Rooftop + battery above 250 kW: 45.53 LKR/kWh in the prioritised window (17:30–21:30, a setting:
  PUCSL may move it ±3 h, ≥ 4 h long), 15.81 LKR/kWh otherwise.
- Export cap: 123 kWh per kW per 30-day cycle (tracked as a running monthly budget).
- Must follow NSO / licensee curtailment instructions (C1 limits are hard export limits).
- Charging from solar only (default; open decision).

## Inputs and outputs

| Direction | What | Where |
|---|---|---|
| in | Forecasts with ranges and curtailment probability | `forecast.v1` / `forecasts`, `notices` |
| in | Tariffs | `tariffs` |
| in | Real battery state | `telemetry.soc_pct` |
| out | Schedules | `battery_schedules`, signed `battery_command.v1` via bridge |
| out | Evaluation runs | `battery_runs` |

## Modules

| Module | Spec |
|---|---|
| `sim` | 15-min slots; PV from fleet or pvlib; battery: capacity, power, SoC limits (10–90 %), charge/discharge efficiency, wear cost per kWh moved = replacement cost / (2 · cycles · capacity · DoD); export limit per slot; monthly export budget. Physics clips what a plan asks (as in the seed). |
| `events` | Curtailment events from real low-demand days (weekends, Poya, Vesak, holidays) using C1 outputs or PUCSL data; with and without advance notice. |
| `scheduler` | `Scheduler` protocol: `plan(state, forecast, tariffs, horizon) -> Schedule`. Implementations: `rule` (charge ASAP, discharge in window), `perfect_foresight` (MILP on true future, upper bound), `mpc` (re-plan every 15 min on median forecast), `scenario_mpc` (shared first decision across weighted scenarios), `learned` (policy trained in `env`). The LP is in the seed `scheduler.py`; keep its tie-breaker. |
| `env` | Gymnasium environment wrapping `sim` (obs: SoC, time, forecasts, prices, limit; action: charge/discharge kW); reward = income − wear. |
| `service` | FastAPI `POST /run/replan` (all battery sites), `GET /health`. |
| `eval` | Same unseen days for every strategy. |

## Evaluation (thesis tables)

Net income per day, % of perfect foresight, curtailed energy saved, spilled energy, cycles and wear,
constraint violations (must be 0), solve time; split curtailment / normal days and notice / no notice.
Experiments: strategy comparison; harder uncertainty; battery size; tariff-window sensitivity;
re-planning frequency; with / without wear cost.

## Acceptance criteria

- [ ] `make eval C=c4 CONFIG=baseline` reproduces the strategy table from a clean checkout.
- [ ] Constraint checks after every simulated day: energy balance closes, SoC within limits, export ≤ limit, monthly cap respected (tests).
- [ ] Schedules published to devices validate against `battery_command.v1`.
- [ ] Solve time for one 36 h plan < 2 s on a laptop.
