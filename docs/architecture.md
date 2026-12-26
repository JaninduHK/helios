# Architecture and System Design — Proportional Solar Curtailment Platform

Version 1 · 12 December 2026 · HELIOS team

This is the reference design the code is built from: one monorepo, four independently testable research components, joined by a cloud platform through MQTT, REST and a shared database. Working name: **HELIOS** (Harmonised Energy Limiting through Intelligent Optimisation of Solar); change it in one place (`project.yaml`) if the team picks another.

## 1. Goals, scope and constraints

**Goal.** A working research prototype that forecasts surplus solar, allocates fair percentage limits, applies them securely to (simulated and lab) inverters, detects faults during curtailment, and schedules batteries around curtailment, with an evaluation harness that produces the thesis results for each component.

**In scope:**

- The four components (C1 curtailment, C2 fault detection, C3 secure IoT controller, C4 battery scheduling) as separate packages, each runnable and evaluable on its own.
- A cloud platform that integrates them: API, broker, database, scheduler, dashboards.
- Simulators that stand in for things we don't have: a plant fleet, an inverter (SunSpec over Modbus), a battery, and an attacker.
- Data pipelines for public data (PUCSL GenData, Open-Meteo, holiday calendar).

**Out of scope:** connection to the real CEB grid; production-grade high availability; payment or billing; mobile apps (the web dashboard is responsive instead).

**Constraints that shape the design:**

| Constraint | Consequence |
| --- | --- |
| Each member is assessed on their own component | Components share only versioned schemas and topics, never each other's code; each has its own tests and evaluation |
| Real plant-level data may not arrive | Every input has a simulator or public-data stand-in behind the same interface |
| Limited hardware (ESP32-S3, a USB-RS485 adapter, laptops) | Everything runs on one laptop with Docker Compose; the device can be the real ESP32 or a Python device emulator |
| Supervisor guidance: don't commit to specific models | Model choices sit behind a plug-in interface and are chosen by experiment |
| Security is a research claim (C3) | Mutual TLS, per-device identity and signed commands are on from day one, not added later |

## 2. System context

Three kinds of people use the platform, three public services feed it, and devices at each site connect to it.

| Actor or system | Role | How it connects |
| --- | --- | --- |
| **Grid operator** (CEB / NSO) | Sees forecasts, required reduction, per-plant limits and compliance; approves or overrides a curtailment plan | Web dashboard (operator role) |
| **Plant owner** (ground-mounted or rooftop) | Sees notices, current limit, lost revenue, fault alerts | Web dashboard (owner role) |
| **Battery owner** | Sees the battery plan, state of charge, income | Web dashboard (owner role) |
| **Installer / admin** | Registers plants and devices, commissions devices with a claim code | Web dashboard (admin role), REST |
| **IoT device** (ESP32-S3 or emulator) at each inverter | Applies limits and battery setpoints, sends telemetry | MQTT over mutual TLS |
| **Inverter** (SunSpec simulator, lab emulator, later a real unit) | Produces power, obeys the limit | Modbus TCP or RS-485 from the device |
| **PUCSL GenData portal** | 15-minute national dispatch by plant and source, day-ahead schedule | Batch download job |
| **Open-Meteo** | Archived and live weather forecasts; actual weather | Batch and scheduled download jobs |
| **Holiday calendar** | Public, bank and Poya holidays | `holidays` package, built once a year |

## 3. Architecture

The platform is a set of small services around one database; everything that reaches a device goes through the bridge and the mutual-TLS broker.

![Architecture](img/architecture.png)

```text
                 ┌───────────────────── Cloud platform (Docker Compose) ─────────────────────┐
                 │  Dashboard (React) ──► API (FastAPI)               Scheduler (jobs)        │
                 │                          ▲                                                   │
                 │  C1 Curtailment          │                         C2 Fault detection      │
                 │        ▲                 │                                ▲                │
                 │        ▼                 ▼                                ▼                │
                 │  ══════════ PostgreSQL + TimescaleDB (each service owns its tables) ══════ │
                 │        ▲                 ▲                                ▲                │
                 │  Ingest                C4 Battery scheduling        Bridge (C3 cloud side)  │
                 └────▲───────────────────────────────────────────────────────▲──────────────┘
                      │ batch download                                         │ MQTT topics
                 Public data (PUCSL GenData, Open-Meteo)               MQTT broker (mutual TLS)
                                                                               ▲
                                              Simulators ┄┄┄┄┄┄┄┄┄┄►   C3 IoT device (ESP32 / emulator)
                                                                               ▲ Modbus
                                                                        Inverter + battery
```

Services above and below the database band read and write only their own tables. The bridge is the only service that talks to devices, and the simulators can stand in for any device, inverter or battery, so the whole system runs without hardware.

## 4. Services and responsibilities

Each service is one folder, one container and one owner; services talk only through the broker, REST and the database tables they own.

| Service | Owner | Responsibility | Owns (writes) | Reads |
| --- | --- | --- | --- | --- |
| `ingest` | C1 | Download PUCSL dispatch, weather forecasts and actuals, calendar; clean and align to 15 min | `dispatch`, `weather_*`, `calendar` | external sources |
| `forecast` (C1) | C1 | Train and serve probabilistic solar and demand forecasts with calibrated ranges | `forecasts`, model registry | `dispatch`, `weather_*`, `calendar` |
| `allocator` (C1) | C1 | Compute required reduction at a risk level; solve fair, revenue-aware allocation; publish plans and notices | `curtailment_plans`, `allocations`, `notices` | `forecasts`, `plants`, `telemetry` |
| `api` | shared | REST API for dashboards and admin; auth and roles; device registry and commissioning | `plants`, `devices`, `inverters`, `users` | all (read-only views) |
| `bridge` (C3 cloud side) | C3 | Signs and publishes commands; receives hello, telemetry, acks, security events; maps device to plant | `commands`, `acks`, `telemetry`, `security_events` | `allocations`, `battery_schedules`, `devices` |
| `broker` | C3 | Mosquitto with mutual TLS and per-device ACLs | — | — |
| `firmware` (C3 device) | C3 | Reads and limits the inverter; verifies commands; anomaly score; fail-safe | on-device state | MQTT, Modbus |
| `faults` (C2) | C2 | Train and run the curtailment-aware fault classifier and explanations | `fault_alerts`, model registry | `telemetry`, `allocations` |
| `battery` (C4) | C4 | Simulator, baselines, forecast-aware planner, learning-based scheduler | `battery_schedules`, `battery_runs` | `forecasts`, `notices`, `tariffs`, `telemetry` |
| `scheduler` | shared | Runs the 15-minute and daily jobs in order | job log | — |
| `dashboard` | shared | React web app: operator, owner and admin views | — | `api` |
| `sim` | shared | Plant-fleet, inverter (SunSpec), battery and device emulators; attack simulator (C3) | simulated telemetry | MQTT, Modbus |
| `db` | shared | PostgreSQL + TimescaleDB | — | — |

## 5. Key flows

Five flows cover everything the platform does; each is a test scenario in the integration suite.

**A. Day-ahead planning** (daily at 18:00 local, then re-run every 15 minutes during the day)

1. `ingest` pulls the latest weather forecast and yesterday's dispatch.
2. `forecast` writes solar and demand forecasts for the next 36 h: P10 / P50 / P90 per 15-minute slot, calibrated.
3. `allocator` computes the surplus per slot (solar + must-run − demand + margin) at the chosen risk level, and the probability of curtailment.
4. If a slot needs curtailment, `allocator` solves the allocation and stores a **draft plan** with a % limit per plant per slot.
5. The operator reviews the draft in the dashboard and approves it (or it auto-approves after a set time in simulation runs).
6. `allocator` publishes notices: plant owners see them; `battery` receives probability and expected limits.

**B. Applying a limit**

1. At the slot's start (or earlier, with a start time), `bridge` builds one command per affected device, signs it with the operations key and publishes it on `devices/<device_id>/cmd/limit`.
2. The device checks: device id, signature, freshness, replay, range, rate, time window, consistency with the day-ahead plan, anomaly score.
3. Accepted: the device writes the limit to the inverter (SunSpec Model 123) and publishes an `ack`. Rejected: it publishes an `ack` with the reason and a `security` event.
4. Telemetry shows the new output; `api` marks the plant compliant or not.
5. When the window ends, the device releases the limit by itself, even if offline.

**C. Telemetry to fault alerts**

1. Devices publish telemetry every 5 s (configurable), including the active limit.
2. `bridge` writes it to `telemetry` (a TimescaleDB hypertable).
3. `faults` reads windows of telemetry with the active limit, classifies them, and writes `fault_alerts` with type, confidence and explanation.
4. The dashboard shows alerts to the owner and the operator.

**D. Battery re-planning** (every 15 minutes)

1. `battery` reads the newest forecast, notices, tariffs and the real battery state from telemetry.
2. It re-solves the plan for the next 24–36 h and stores it in `battery_schedules`.
3. `bridge` signs and publishes the schedule on `devices/<device_id>/cmd/battery`; the device stores it and follows it, falling back to a simple rule if no valid schedule is held.

**E. Device commissioning**

1. Admin registers a plant, then a device by its id (`dev-` + MAC) and certificate fingerprint; `api` returns a one-time claim code (QR).
2. Installer scans the code: `api` links the device to the plant.
3. The device connects with its certificate and publishes `hello` with the inverter's maker and serial; `api` records the inverter and marks the device ONLINE.

## 6. Data model

One PostgreSQL database with TimescaleDB; time-series tables are hypertables keyed by time in UTC; every table has one owning service (section 4). Migrations are managed with Alembic in `platform/db/`.

| Table | Holds | Key fields |
| --- | --- | --- |
| `plants` | Each solar site | `plant_id`, name, type (ground / rooftop), capacity\_kw, tariff scheme, district, feeder, has\_battery |
| `devices` | Each IoT device | `device_id` (dev-MAC), `plant_id`, cert fingerprint, status (REGISTERED / COMMISSIONED / ONLINE / OFFLINE), last\_seen |
| `inverters` | Inverters found by devices | `inverter_id`, `device_id`, maker, model, serial, rated\_w |
| `users` | Dashboard users | id, role (operator / owner / admin), plant links |
| `dispatch` (hyper) | PUCSL 15-min dispatch | ts, plant\_or\_source, mw, kind (actual / day-ahead) |
| `weather_forecast` (hyper) | Archived and live forecasts | ts, point, issue\_lead (day0 / day1), variables |
| `weather_actual` (hyper) | Observed / reanalysis weather | ts, point, variables |
| `calendar` | Day features | date, weekend, holiday, poya, adjacent, outage |
| `forecasts` (hyper) | Model outputs | ts, target (solar / demand), issue\_time, p10, p50, p90, model\_version |
| `curtailment_plans` | One plan per run | plan\_id, created\_at, risk\_level, status (draft / approved / superseded), required\_mw per slot |
| `allocations` | Per-plant limits | plan\_id, plant\_id, slot\_start, limit\_pct, expected\_loss\_lkr |
| `notices` | Messages to owners and C4 | plant\_id, window, probability, expected limit, sent\_at |
| `commands` | Every signed command sent | cmd\_id, device\_id, type (limit / battery), body, seq, issued\_at |
| `acks` | Device responses | cmd\_id, accepted, reason, received\_at |
| `telemetry` (hyper) | Device readings | ts, device\_id, ac\_power\_w, dc\_v, dc\_a, ac\_v, freq, active\_limit\_pct, soc\_pct, status |
| `security_events` | Rejected or anomalous commands | ts, device\_id, reason, anomaly\_score |
| `fault_alerts` | C2 outputs | ts, device\_id, fault\_type, confidence, explanation, model\_version |
| `tariffs` | PUCSL rates by scheme and period | scheme, window, lkr\_per\_kwh, valid\_from, valid\_to |
| `battery_schedules` | C4 plans | device\_id, created\_at, slots (start, charge\_kw, discharge\_kw), expected\_income |
| `battery_runs` | C4 evaluation runs | run\_id, strategy, day, income, wear, spill, cycles |

## 7. Interfaces

All messages are JSON validated against schemas in `shared/schemas/` (JSON Schema, versioned `v1`); Python models are generated from them with Pydantic so services cannot drift apart. Times are UTC epoch seconds on the wire and ISO 8601 in the API.

**MQTT topics** (broker enforces that a device can use only its own `<device_id>`):

| Topic | Direction | QoS | Payload |
| --- | --- | --- | --- |
| `devices/<id>/hello` | device → cloud | 1 | firmware version, inverter maker / model / serial / rated W |
| `devices/<id>/telemetry` | device → cloud | 0 | readings incl. `active_limit_pct`, `soc_pct` |
| `devices/<id>/ack` | device → cloud | 1 | `cmd_id`, `accepted`, `reason` |
| `devices/<id>/security` | device → cloud | 1 | rejected command summary, anomaly score |
| `devices/<id>/status` | device → cloud (retained, LWT) | 1 | `online` / `offline` |
| `devices/<id>/cmd/limit` | cloud → device | 1 | signed limit command |
| `devices/<id>/cmd/battery` | cloud → device | 1 | signed battery schedule |

**Signed command** (ECDSA P-256 over SHA-256; the signature is DER, base64):

```text
canonical = "v1|{cmd_id}|{device_id}|{limit_pct}|{start}|{end}|{issued_at}|{seq}|{priority}|{key_id}"
```

```json
{"v": 1, "cmd_id": "c-7f3a", "device_id": "dev-24A1B2C3D4E5", "limit_pct": 70,
 "start": 1796700600, "end": 1796722200, "issued_at": 1796699900, "seq": 1042,
 "priority": "normal", "key_id": "ops-2026-1", "sig": "MEUCIQ..."}
```

Battery schedules use the same envelope with `slots` in place of `limit_pct`, and the canonical string includes a SHA-256 of the slots array.

**Forecast message** (C1 → C4 and dashboard):

```json
{"plant_id": "P0017", "issued_at": "2026-12-05T12:30:00Z", "slot_minutes": 15,
 "slots": [{"start": "2026-12-06T03:30:00Z", "pv_kw_p10": 210, "pv_kw_p50": 260, "pv_kw_p90": 300,
            "curtail_prob": 0.7, "limit_pct_if_curtailed": 60}]}
```

**REST API** (`/api/v1`, OpenAPI generated by FastAPI; JWT auth with roles):

| Endpoint | Role | Purpose |
| --- | --- | --- |
| `POST /plants`, `GET /plants/{id}` | admin | Register and read plants |
| `POST /devices` → claim code | admin | Register a device |
| `POST /commission` | installer | Link device to plant with claim code |
| `GET /forecasts?target&from&to` | operator | Forecasts with ranges |
| `GET /plans/latest`, `POST /plans/{id}/approve` | operator | Review and approve curtailment |
| `GET /plants/{id}/status` | owner | Limit, output, compliance, notices |
| `GET /plants/{id}/alerts` | owner, operator | Fault alerts |
| `GET /devices/{id}/battery-plan` | owner | Battery schedule and expected income |
| `GET /security-events` | operator | Rejected commands |
| `POST /internal/hello` | bridge (service token) | Record inverter on hello |

## 8. Component designs

Every component has the same shape: a library (`src/`), a service wrapper that runs it on the platform, a plug-in interface for the method under study, and an `eval/` harness that reproduces its thesis tables from a config file.

**C1 — Forecast-driven fair curtailment** (`components/c1_curtailment/`)

| Module | Responsibility |
| --- | --- |
| `features` | Build the 15-minute training table: dispatch, demand (sum of sources), weather forecasts by lead time, clear-sky terms, calendar |
| `models` | `Forecaster` interface: `fit(X, y)`, `predict_quantiles(X, qs) -> DataFrame`; baselines (persistence, smart persistence, day-ahead schedule) plus experimental models as plug-ins |
| `calibrate` | Conformal calibration of ranges; coverage report |
| `surplus` | Required reduction per slot at a risk level; probability of curtailment from scenarios |
| `allocate` | LP: minimise weighted revenue loss subject to meeting the reduction, per-plant bounds and a fairness constraint; equal-% and full-shutdown baselines |
| `fleet` | Simulated plant fleet (capacity, type, tariff, location) built from PUCSL capacity figures |
| `eval` | Walk-forward backtest; pinball loss / CRPS, coverage, safety-margin violations, Jain's index, revenue loss |

**C2 — Curtailment-aware fault detection** (`components/c2_faults/`)

| Module | Responsibility |
| --- | --- |
| `datasets` | Loaders for GPVS-Faults (MPPT, IPPT) and the shading dataset; label mapping to normal + five faults |
| `windows` | Windowing at the dataset's rate and at the IoT rate (resampled) |
| `features` | Power-limit ratio, phase balance, DC/AC consistency and statistical features |
| `models` | `FaultClassifier` interface: `fit`, `predict_proba`, `explain`; models chosen by experiment |
| `curtail_aug` | Creates curtailed versions of normal and fault data, so the active limit is a real input |
| `eval` | Accuracy, F1, false-alarm rate and detection time, split normal vs curtailed, full vs IoT rate |

**C3 — Secure IoT inverter controller** (`components/c3_iot/`; seed: the tested IoT starter kit)

| Module | Responsibility |
| --- | --- |
| `firmware/` | ESP32-S3 (ESP-IDF or Arduino via PlatformIO): Modbus/SunSpec driver, MQTT over mTLS, command verifier, schedule store, anomaly model, fail-safe state machine |
| `device_emulator/` | Python twin of the firmware with the same checks, so the platform can run without hardware |
| `bridge/` | Cloud side: signing, publishing, ingesting hello / telemetry / ack / security |
| `pki/` | CA, broker, device and operations keys; rotation script |
| `attack_sim/` | Replay, forgery, tampering, flooding, out-of-range, off-schedule and slow-drift attacks against the device or emulator |
| `eval` | Detection rate, false rejections, added latency, setpoint accuracy, CPU / RAM / flash use |

**C4 — Smart battery scheduling** (`components/c4_battery/`; seed: the battery starter kit)

| Module | Responsibility |
| --- | --- |
| `sim` | PV, load, battery (efficiency, limits, wear), tariffs (17:30–21:30 window as a setting), monthly export cap |
| `events` | Curtailment events from real low-demand days (weekends, Poya, Vesak) and C1 notices |
| `scheduler` | `Scheduler` interface: `plan(state, forecast, tariffs) -> schedule`; rule baseline, perfect-foresight MILP, forecast-aware MPC (deterministic and scenario), learning-based scheduler |
| `env` | Gymnasium environment wrapping `sim` for the learning-based scheduler |
| `eval` | Income gain, curtailed energy saved, wear, gap to optimum; split by curtailment / normal and notice / no notice |

## 9. Cross-cutting concerns

**Security**

- Mutual TLS on the broker; each device's certificate CN is its `device_id`; ACLs limit each device to its own topics; the bridge uses a service certificate.
- Commands are signed with an operations key held only by `bridge`; devices hold the public key; replay protection by sequence number stored on the device.
- Secrets never in git: `.env` and `secrets/` are ignored; a `secrets.example` documents what is needed; private keys are generated locally by `pki/` scripts.
- API: JWT with roles; admin actions logged; rate limits on login and commissioning.
- All attack testing only against our own lab devices and emulators.

**Reliability and safety**

- The device keeps working offline: it holds the last limit until its window ends, then returns to 100 %; it keeps a stored battery schedule and falls back to a simple rule.
- Default limit on any uncertainty is the safe one (hold the current limit, never jump to an untrusted value).
- The scheduler is idempotent: a re-run for the same slot replaces, never duplicates, plans and commands.

**Testing**

| Level | What | Tool |
| --- | --- | --- |
| Unit | Every module; property tests for the LP (reduction met, bounds held) and the verifier (each attack rejected) | pytest, hypothesis |
| Contract | Every message against its JSON Schema, both sides | pytest + jsonschema |
| Integration | Flows A–E end to end on Docker Compose with emulated devices | pytest + testcontainers |
| Hardware-in-the-loop | Firmware against the SunSpec simulator and the lab emulator | scripted runs |
| Firmware | Verifier and state machine on host | PlatformIO native tests (Unity) |

**Reproducibility**

- Every experiment is a config file in `eval/configs/`; runs log parameters, data version, seed and metrics to MLflow; thesis tables are regenerated by one command per component.
- Raw data is never edited; derived data is rebuilt by pipeline steps; a data version hash is stored with every model.
- Train / validation / test splits are by time, fixed in config.

**Observability:** structured JSON logs from every service; a health endpoint per service; Prometheus metrics for message rates, ack latency and rejected commands; a Grafana board in development.

## 10. Tech stack and repository layout

| Area | Choice |
| --- | --- |
| Language | Python 3.12 for services and research; C++ for firmware; TypeScript for the dashboard |
| Services | FastAPI, Pydantic v2, paho-mqtt v2, SQLAlchemy 2 + Alembic |
| Data | PostgreSQL 16 + TimescaleDB, pandas, pyarrow (Parquet for research datasets) |
| Research | scikit-learn, PyTorch, Pyomo + HiGHS, Gymnasium, pvlib, MLflow |
| Messaging | Eclipse Mosquitto 2 with mutual TLS |
| Firmware | ESP32-S3, PlatformIO, mbedTLS, Modbus RTU / TCP |
| Dashboard | React + Vite + TypeScript, a chart library, role-based views |
| Scheduling | APScheduler inside `scheduler` |
| Packaging | uv workspaces (one `pyproject.toml` per package), Docker Compose |
| Quality | ruff, mypy, pytest, pre-commit, GitHub Actions CI |

**Repository layout** (one monorepo):

```text
helios/
  project.yaml               # name, ports, shared settings
  docs/                      # this design, ADRs, component specs
  shared/
    schemas/                 # JSON Schemas v1 (messages, API models)
    helios_common/           # generated Pydantic models, logging, config, time utils
  platform/
    api/  bridge/  scheduler/  ingest/  db/  broker/  dashboard/
  components/
    c1_curtailment/  c2_faults/  c3_iot/  c4_battery/
      src/  service/  eval/  tests/  README.md
  sim/
    fleet/  inverter_sunspec/  battery/  device_emulator/
  data/                      # raw/ and derived/ (git-ignored, DVC or scripts)
  infra/
    docker-compose.yml  .env.example
  .github/workflows/
```

Each component folder can be lifted out and run alone, so each member's work stays clearly theirs for assessment.

## 11. Deployment and environments

Everything runs with one `docker compose up` on a laptop; there is no production environment.

| Environment | Purpose | What runs |
| --- | --- | --- |
| `dev` | Daily development | All platform services, DB, broker, MLflow, Grafana; device emulators and the inverter simulator |
| `lab` | Hardware-in-the-loop | Same as dev, plus the real ESP32-S3 on the LAN talking to the SunSpec simulator or the low-voltage emulator over RS-485 |
| `eval` | Thesis experiments | Each component's `eval/` harness in its own container against frozen data versions; no broker needed |
| `demo` | Panel demonstrations | dev with a seeded scenario (a sunny Poya day) replayed at 60× speed |

**Ports** (set in `project.yaml`): API 8000, dashboard 5173, broker 8883 (TLS only), DB 5432, MLflow 5000, Grafana 3000. The broker accepts only TLS with client certificates; no plain port is opened.

**Time:** a simulated clock (`HELIOS_CLOCK=sim`, with a speed factor) lets the scheduler and emulators replay any historical day; `real` uses wall time.

## 12. Build order

Build the skeleton and contracts first, so the four components can then be developed in parallel without blocking each other.

1. **Foundation:** monorepo, `project.yaml`, uv workspace, CI, pre-commit, Docker Compose with DB, broker (mTLS) and MLflow.
2. **Contracts:** JSON Schemas for every message, generated Pydantic models, DB migrations for all tables, contract tests.
3. **Simulators:** plant fleet, SunSpec inverter, battery, device emulator, simulated clock.
4. **Thin vertical slice:** ingest one day of dispatch → a baseline forecast → an equal-% allocation → signed command → emulated device → telemetry → dashboard. Proves every interface end to end.
5. **Components in parallel:** C1, C2, C3, C4 each grow from baseline to research method behind their interface, with their `eval/` harness.
6. **Integration:** flows A–E as automated tests; the demo scenario.
7. **Hardening:** firmware on the ESP32-S3, attack simulator runs, observability, documentation.

**Design artifacts** (generated from this design):

| Artifact | Purpose |
| --- | --- |
| `docs/architecture.md` | This design, as a file in the repo |
| `docs/specs/c1…c4.md` | One spec per component: scope, interfaces, modules, acceptance criteria, evaluation metrics |
| `docs/specs/platform.md` | API, bridge, scheduler, ingest, dashboard specs with acceptance criteria |
| `shared/schemas/*.json` | The message contracts, ready to generate models from |
| `docs/adr/0001…0008.md` | Architecture decision records for the main choices (monorepo, MQTT + mTLS, signed commands, TimescaleDB, plug-in models, simulated clock) |
| `docs/backlog.md` | Ordered tasks with acceptance criteria, one per branch and pull request |
| Seed code | IoT starter kit, battery starter kit, PUCSL and weather download scripts, placed in their component folders |

## 13. Open decisions

These need the team or supervisor before the related code is written; until then the design default applies.

| Decision | Default until decided | Who decides |
| --- | --- | --- |
| Project name | HELIOS (working name) | Team |
| Firmware framework: ESP-IDF or Arduino on PlatformIO | Arduino on PlatformIO (seed firmware), ESP-IDF later if needed | C3 owner |
| Does the operator approve every plan, or only above a threshold? | Approve every plan; auto-approve in simulation | Supervisor |
| Battery may charge from the grid? | No, solar only | Supervisor |
| Fairness definition in the allocation | Equal share of lost revenue, measured by Jain's index | C1 owner with supervisor |
| Plant-level solar data source | Simulated fleet from PUCSL capacity; replaced if CEB data arrives | Data request outcome |
| Hosting for the final demo | Laptop with Docker Compose | Team |
| GitHub organisation and access | One private repo, four members plus supervisor | Team |
