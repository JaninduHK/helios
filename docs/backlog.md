# Backlog

One task per branch and pull request. Take the first `todo` task whose dependencies are `done`,
unless the owner names another. When finished: set status to `done`, add a line to `docs/CHANGELOG.md`.

Status values: `todo`, `in-progress`, `done`, `blocked`.
Phases follow `docs/architecture.md` §12. After K3, the C1–C4 tracks can run in parallel.

## Overview

| ID | Task | Owner | Depends on | Status |
|---|---|---|---|---|
| F1 | Repo skeleton, uv workspace, Makefile, CI, pre-commit | team | — | in-progress |
| F2 | Docker Compose: db, broker (mTLS), mlflow; `make certs` | C3 | F1 | todo |
| F3 | `helios_common`: config, clock, log, slots | team | F1 | in-progress |
| K1 | Model generation from schemas + contract tests | team | F3 | todo |
| K2 | `helios_common.signing` + mqtt wrapper, test vectors | C3 | K1 | todo |
| K3 | DB migrations for all tables, roles and grants | team | F2 | todo |
| S1 | SunSpec inverter simulator (port seed) | C3 | F1 | todo |
| S2 | Device emulator (topics, checks, reason codes) | C3 | K2, S1 | todo |
| S3 | Plant fleet + battery simulators | C1 / C4 | F3 | in-progress |
| P1 | Ingest: PUCSL dispatch + weather + calendar (port seed) | C1 | K3 | in-progress |
| P2 | API: auth, roles, registry, commissioning | team | K3 | todo |
| P3 | Bridge: ingest messages, sign and publish commands | C3 | K2, K3, P2 | todo |
| P4 | Scheduler with simulated clock | team | P3 | todo |
| V1 | Thin vertical slice end to end | team | P1–P4, S2, S3 | todo |
| C1-1 | C1 features + baseline forecasters + backtest | C1 | P1 | in-progress |
| C1-2 | C1 conformal calibration + surplus + probability | C1 | C1-1 | done |
| C1-3 | C1 fair LP allocation + baselines | C1 | C1-2 | done |
| C1-4 | C1 experimental forecasters (plug-ins) + eval tables | C1 | C1-3 | done |
| C1-5 | C1 service: forecast and plan jobs on the platform | C1 | C1-3, P4 | done (P4 hook-up open) |
| C1-6 | C1 thesis results: ablations + results index | C1 | C1-4 | in-progress |
| C2-1 | C2 datasets, labels, windows | C2 | F3 | todo |
| C2-2 | C2 curtailment augmentation + features | C2 | C2-1 | todo |
| C2-3 | C2 classifier interface, unaware/aware baselines, eval | C2 | C2-2 | todo |
| C2-4 | C2 experimental models + explanations | C2 | C2-3 | todo |
| C2-5 | C2 service: scan telemetry, write alerts | C2 | C2-4, P3 | todo |
| C3-1 | Firmware: port seed, build, SunSpec over TCP | C3 | S1 | todo |
| C3-2 | Firmware: verifier + native tests with vectors | C3 | C3-1, K2 | todo |
| C3-3 | Firmware: schedule store, fail-safe states, RS-485 | C3 | C3-2 | todo |
| C3-4 | Attack simulator + eval (emulator) | C3 | S2 | todo |
| C3-5 | On-device anomaly model (train on host, export) | C3 | C3-4 | todo |
| C3-6 | Hardware runs + resource and latency measurements | C3 | C3-3, C3-5 | todo |
| C4-1 | C4 port seed: sim, LP, strategies, eval harness | C4 | S3 | todo |
| C4-2 | C4 real data: pvlib PV, real low-demand days, monthly cap | C4 | C4-1, P1 | todo |
| C4-3 | C4 scenario MPC + experiments | C4 | C4-2 | todo |
| C4-4 | C4 Gymnasium env + learned scheduler | C4 | C4-2 | todo |
| C4-5 | C4 service: re-plan job, signed schedules via bridge | C4 | C4-3, P3 | todo |
| D1 | Dashboard: operator views | team | V1 | todo |
| D2 | Dashboard: owner and admin views | team | D1 | todo |
| I1 | Integration tests: flows A–E | team | C1-5, C2-5, C4-5, D1 | todo |
| I2 | Demo scenario: sunny Poya day at 60× | team | I1 | todo |
| H1 | Observability: metrics, Grafana board, health checks | team | I1 | todo |
| H2 | Documentation pass and thesis reproduction commands | team | I2 | todo |

---

## Foundation

### F1 — Repo skeleton, uv workspace, Makefile, CI, pre-commit
- Create the folder layout in `docs/architecture.md` §10 with empty packages and READMEs.
- uv workspace; ruff, mypy, pytest; pre-commit; GitHub Actions running lint + tests on PRs.
- Makefile targets `setup`, `up`, `down`, `test`, `test-int`, `models`, `lint`, `certs`, `eval` (stubs that print "not yet implemented" are fine for later ones).
- An import-linter rule that fails CI if one `components/cX` imports another.

Acceptance:
- [ ] `make setup && make lint && make test` pass on a clean clone.
- [ ] CI runs on a PR and is green.
- [ ] A deliberate cross-component import fails CI (test or documented check).

### F2 — Docker Compose: db, broker, mlflow; `make certs`
- `infra/docker-compose.yml` with PostgreSQL 16 + TimescaleDB, Mosquitto (port from `seed/c3_iot/cloud`), MLflow; health checks.
- `make certs` (port `seed/c3_iot/cloud/make_certs.sh`): CA, broker, bridge, device, ops signing key into `secrets/`.
- `infra/.env.example` documents every variable.

Acceptance:
- [ ] `make up` brings all three healthy; `mosquitto_sub` without a cert is refused; with a device cert it connects.

### F3 — `helios_common`: config, clock, log, slots
- As `docs/specs/platform.md` §1.

Acceptance:
- [ ] Unit tests for config precedence, sim clock speed, slot maths (incl. Asia/Colombo conversions).

### K1 — Model generation from schemas + contract tests
- `make models` generates Pydantic models from `shared/schemas/*.v1.json` into `helios_common/models/`.
- Contract tests: every example validates; every generated model round-trips its example.

Acceptance:
- [ ] CI fails if models are stale or an example is invalid.

### K2 — Signing + MQTT wrapper
- `helios_common.signing` and `helios_common.mqtt` per platform spec §1 and `shared/schemas/README.md`.

Acceptance:
- [ ] Reproduces `examples/signing_test_vectors.json` canonical strings exactly and verifies both signatures with the test public key.
- [ ] Any single-field change fails verification (property test).

### K3 — DB migrations, roles, grants
- Alembic migrations for every table in architecture §6; hypertables; one role per service; grants by ownership.

Acceptance:
- [ ] Upgrade/downgrade on empty DB; a role writing another service's table is refused (test).

## Simulators

### S1 — SunSpec inverter simulator
- Port `seed/c3_iot/simulator/sunspec_sim.py` (pymodbus 3.8.6) to `sim/inverter_sunspec`; add Model 124 (storage) registers; scenario input (irradiance profile) instead of a fixed sun value.

Acceptance:
- [ ] `seed` test client steps pass against it (limit 60 % → output ≈ 60 % of available).

### S2 — Device emulator
- Python twin of the firmware per C3 spec: topics, verifier order and reason codes, schedule store, fail-safe, Modbus to S1. Many devices per process.

Acceptance:
- [ ] Each reason code is produced by a test command; a valid command changes S1's output; duplicate re-delivery is not re-applied.

### S3 — Fleet and battery simulators
- As platform spec §9.

Acceptance:
- Done so far: register of 40 simulated plants (`sim/fleet`, `make fleet`). Open: PV profile per plant, battery simulator.
- [ ] Fleet of 40 plants with batteries on some; PV profile per plant from weather points; battery follows setpoints within limits.

## Platform

### P1 — Ingest
- Port `seed/data_scripts/*` into idempotent jobs; fixture of 14 days in `tests/fixtures/`.

Acceptance:
- [ ] Re-run does not duplicate rows; data quality report produced; `make data-sample` works offline.

### P2 — API
- As platform spec §4 (port `seed/c3_iot/cloud/registry_api.py`).

Acceptance:
- [ ] Spec §4 checklist.

### P3 — Bridge
- As platform spec §5 (port seed bridge and signing).

Acceptance:
- [ ] Spec §5 checklist.

### P4 — Scheduler
- As platform spec §6.

Acceptance:
- [ ] Spec §6 checklist.

### V1 — Thin vertical slice
- One day from the fixture: ingest → smart-persistence forecast → equal-% plan → approve → signed commands → emulated devices → telemetry → API shows compliance.

Acceptance:
- [ ] One `pytest -m slice` test runs the whole chain in sim time and asserts measured output follows the plan within 5 %.

## C1 — Forecast-driven fair curtailment (KARANAYAKA)

### C1-1 Features + baselines + backtest
Acceptance:
- [ ] Training table built from DB/parquet per spec; leakage test (no feature uses information after issue time).
- [ ] Persistence, smart persistence and day-ahead baselines with walk-forward metrics table.

### C1-2 Calibration + surplus + probability
Acceptance:
- [x] Coverage 80 % ± 3 % on calibration window; surplus and probability per slot written as `forecast.v1` (target `surplus`).
  Accepted by the owner 2026-12-19 with a note: day-ahead solar averages 83.6 % and rest-day demand 83.8 % on the calibration window (slightly too wide, the cautious side). On the unseen test window the solar forecast covers 81.0 % and demand 78.7 %.

### C1-3 Fair LP allocation + baselines
Acceptance:
- [x] LP property tests (spec); equal-% and full-shutdown baselines; Jain's index and revenue loss reported.
- [x] Owner decides how δ is measured and which method is published: relative δ = 0.1, `lp_fair` (2026-12-20, scope.md §5).

### C1-4 Experimental forecasters + eval tables
Acceptance:
- [x] At least two plug-in forecasters compared to baselines by config only; thesis tables regenerated by one command (`make thesis`).

### C1-5 Service on the platform
Acceptance:
- [x] Scheduler jobs `forecast_day_ahead`, `plan_day_ahead`, `replan_intraday` produce valid plans in sim time (C1 runner, Vesak 2026 at 60×: 24 min for the day, 23 valid plans, 920 valid notices; `make c1-sim`).
- Note (owner, 2026-12-23): built before P4 and K3; C1 runs its own sim-time runner and a SQLite file with the §6 table names. Swap in P4 (HTTP calls) and the team DB (`HELIOS_DB_URL`) when they exist.

### C1-6 Thesis results: ablations + results index
Acceptance:
- [x] One command (`make thesis`) builds every C1 table and figure; index in `components/c1_curtailment/eval/RESULTS.md`.
- [x] Ablations by config only: without weather, without calendar (`ablation_forecasts`), risk levels 0.7–0.95 and δ for `lp_fair` and `lp_fair_scenario` (`allocation`); results in `scope.md` §10.
- [ ] Owner reviews the results.

## C2 — Curtailment-aware fault detection (GUNAWARDHANA)

### C2-1 Datasets, labels, windows
Acceptance:
- [ ] Download script + loaders; class counts reported; windows at native and IoT rate.

### C2-2 Curtailment augmentation + features
Acceptance:
- [ ] Curtailed variants created consistently; feature table documented; no recording appears in two splits.

### C2-3 Interface + unaware/aware baselines + eval
Acceptance:
- [ ] Both baselines trained; tables split normal vs curtailed, native vs IoT; false-alarm rate on curtailed normal data reported.

### C2-4 Experimental models + explanations
Acceptance:
- [ ] Plug-in models compared by config; every prediction can produce a plain-words explanation.

### C2-5 Service
Acceptance:
- [ ] `faults_scan` writes `fault_alert.v1` rows from emulated telemetry with an injected fault.

## C3 — Secure IoT controller (UMAMAHESAN)

### C3-1 Firmware port and build
Acceptance:
- [ ] `pio run` builds for esp32-s3; on hardware, prints device id, discovers SunSpec on S1 over TCP, publishes hello and telemetry over mTLS.

### C3-2 Verifier + native tests
Acceptance:
- [ ] `pio test -e native` passes, including both signing test vectors and every reason code.

### C3-3 Schedule store, fail-safe, RS-485
Acceptance:
- [ ] Limit released at window end with broker stopped; HOLD on detected attack; works over RS-485 against S1 `--serial`.

### C3-4 Attack simulator + eval
Acceptance:
- [ ] All scenarios in the C3 spec table produce the expected result against the emulator; results table generated.

### C3-5 On-device anomaly model
Acceptance:
- [ ] Model trained on host from normal command history; exported to C; detection vs false-rejection trade-off reported.

### C3-6 Hardware runs and measurements
Acceptance:
- [ ] Attack scenarios run against the ESP32; latency p95, setpoint accuracy, CPU/RAM/flash recorded.

## C4 — Smart battery scheduling (ATHURALIYA)

### C4-1 Port seed
Acceptance:
- [ ] Seed `run_compare.py` results reproduced inside the new package via `make eval C=c4 CONFIG=baseline`.

### C4-2 Real data
Acceptance:
- [ ] PV from pvlib + weather actuals; events from real low-demand days; monthly export cap as a running budget; constraint checks pass.

### C4-3 Scenario MPC + experiments
Acceptance:
- [ ] Experiments from the spec run by config; results tables split curtailment/normal and notice/no notice.

### C4-4 Learned scheduler
Acceptance:
- [ ] Gymnasium env passes `check_env`; learned policy evaluated on the same unseen days as the others.

### C4-5 Service
Acceptance:
- [ ] `battery_replan` writes schedules; bridge publishes valid signed `battery_command.v1`; emulated battery follows.

## Dashboard, integration, hardening

### D1 / D2 — Dashboard
Acceptance:
- [ ] Views in platform spec §8 render from fixture data; operator approval works end to end; responsive at 390 px.

### I1 — Integration tests (flows A–E)
Acceptance:
- [ ] One test per flow in `docs/architecture.md` §5, run nightly in CI.

### I2 — Demo scenario
Acceptance:
- [ ] `make demo` replays a sunny Poya day at 60× with 40 plants and shows every view.

### H1 — Observability
Acceptance:
- [ ] Health endpoints, Prometheus metrics (message rates, ack latency, rejections), a Grafana board.

### H2 — Documentation
Acceptance:
- [ ] Each component README explains how to reproduce its thesis tables; architecture and specs match the code.
