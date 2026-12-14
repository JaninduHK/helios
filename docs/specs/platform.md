# Spec — Platform services

Covers the shared parts: `shared/helios_common`, `platform/{db,broker,api,bridge,scheduler,ingest,dashboard}`,
`sim/*` and `infra/`. Owners: whole team (the bridge, broker and PKI are part of C3; see `c3_iot.md`).

Source of truth for flows, tables and topics: `docs/architecture.md` §5–§7.

---

## 1. `shared/helios_common`

| Module | Must provide |
|---|---|
| `config` | Load `project.yaml` + environment variables (env wins). Typed settings object. |
| `clock` | `now() -> datetime (UTC)`, `sleep_until(t)`. Modes: `real`, `sim` (start time + speed factor from env `HELIOS_CLOCK`, `HELIOS_SIM_START`, `HELIOS_SIM_SPEED`). All services use it. |
| `log` | Structured JSON logger with service name, request / cmd id. |
| `models` | Pydantic v2 models **generated** from `shared/schemas/*.v1.json` (`make models`, datamodel-code-generator). Do not edit by hand. |
| `slots` | Helpers: 15-minute slot start/end, local↔UTC, horizon ranges. |
| `mqtt` | Thin paho-mqtt v2 wrapper: TLS context from files, publish with schema validation, typed subscribe. |
| `signing` | `canonical_limit(cmd)`, `canonical_battery(cmd)`, `sign(cmd, key)`, `verify(cmd, pubkey)` per `shared/schemas/README.md`. Used by bridge and device emulator (and mirrored in firmware). |

Acceptance:
- [ ] `make models` regenerates models; CI fails if generated files are stale.
- [ ] `clock` in sim mode at speed 60 advances one simulated hour per real minute (test).
- [ ] `signing` round-trip test; a changed field or a different key fails verification; canonical strings match the examples in `shared/schemas/examples/` byte for byte.

## 2. `platform/db`

- PostgreSQL 16 + TimescaleDB extension. Alembic migrations create every table in architecture §6.
- Hypertables: `dispatch`, `weather_forecast`, `weather_actual`, `forecasts`, `telemetry`.
- Each service connects with its own DB role; grants follow the "Owns (writes)" column of §4 (others read-only).
- Retention: `telemetry` raw 90 days, plus a continuous aggregate at 15 minutes kept forever.

Acceptance:
- [ ] `alembic upgrade head` on an empty DB creates all tables; `downgrade base` works.
- [ ] A service role cannot write another service's table (test).

## 3. `platform/broker`

- Eclipse Mosquitto 2, listener 8883 only, `require_certificate true`, `use_identity_as_username true`.
- ACL: devices may publish `devices/%u/{hello,telemetry,ack,security,status}` and subscribe `devices/%u/cmd/#`; the `platform-bridge` identity has readwrite on `devices/#`.
- Port from `seed/c3_iot/cloud/mosquitto.conf` and `acl.conf` (tested).

Acceptance:
- [ ] Client without a certificate is refused; device A cannot publish on device B's topic; device A cannot subscribe to B's commands (integration tests).

## 4. `platform/api` (FastAPI)

- Endpoints: architecture §7 table. OpenAPI at `/api/v1/docs`.
- Auth: JWT (access 30 min, refresh 7 days), roles `operator`, `owner`, `admin`, `installer`; service token for `/internal/*`.
- Device registry and commissioning: port `seed/c3_iot/cloud/registry_api.py` (SQLite → PostgreSQL). Claim codes: 8 hex chars, single use, stored hashed, expire after 30 days.
- Plan approval: `POST /plans/{id}/approve` sets status `approved`, records the user, and emits an internal event (DB `NOTIFY plans_approved`) the bridge listens to.
- Owner views are filtered to the owner's plants.

Acceptance:
- [ ] Wrong claim code → 403; reused claim code → 409.
- [ ] An owner cannot read another owner's plant (test).
- [ ] Approving a plan causes the bridge to publish commands for its first slot (integration).

## 5. `platform/bridge` (C3 cloud side)

- Subscribes `devices/+/{hello,telemetry,ack,security,status}`; device id is taken from the **topic**, never the payload.
- `hello` → `POST /internal/hello` (or direct DB write via the api package); `telemetry` → `telemetry` table (batched inserts, ≤1 s delay); `ack` → `acks`; `security` → `security_events`; `status` → `devices.status`.
- Command publishing: on approved plan slots and on new `battery_schedules`, build one signed command per device, `seq` strictly increasing per device (stored in `commands`), publish QoS 1, record in `commands`.
- Retries: if no `ack` within 30 s, re-publish the same command (same `cmd_id`, same `seq`) up to 3 times; then mark `unacknowledged`.
- Port from `seed/c3_iot/cloud/mqtt_bridge.py` and `command_signing.py`.

Acceptance:
- [ ] Spoofed `device_id` in a payload is ignored (topic wins).
- [ ] Duplicate re-publish is accepted once by the device (ack `duplicate` on repeats is fine) and never double-applied.
- [ ] 500 emulated devices at 5 s telemetry: no message loss over 10 minutes on a laptop.

## 6. `platform/scheduler`

APScheduler jobs, all idempotent, in this order:

| Job | When | Does |
|---|---|---|
| `ingest_weather` | hourly | latest forecasts for all points |
| `ingest_dispatch` | daily 06:00 local | yesterday's PUCSL dispatch |
| `forecast_day_ahead` | daily 18:00 local | C1 forecasts for next 36 h |
| `plan_day_ahead` | after forecast | C1 surplus + allocation → draft plan |
| `replan_intraday` | every 15 min | C1 re-forecast and re-plan for remaining slots |
| `battery_replan` | every 15 min | C4 plans for battery sites |
| `faults_scan` | every 5 min | C2 classifies new telemetry windows |
| `auto_approve` | every minute, sim/demo only | approve drafts older than N minutes |

Each job calls a component's service entry point over HTTP (`/run`) or as a CLI in its container; it never imports component code.

Acceptance:
- [ ] Running a job twice for the same slot leaves one plan / one schedule (test).
- [ ] With `HELIOS_CLOCK=sim`, a full simulated day runs in under 30 minutes at speed 60.

## 7. `platform/ingest`

- Port `seed/data_scripts/pucsl_gendata.py` (dispatch, day-ahead, plants) and `fetch_inputs.py` (Open-Meteo previous-runs and archive, holidays) into idempotent jobs writing to the DB and to `data/derived/*.parquet`.
- Respect the public services: one request at a time to PUCSL, ≥1 s pause, retry with back-off.
- Data quality report per run: missing slots, duplicates, negative values.

Acceptance:
- [ ] Re-running a date range does not duplicate rows.
- [ ] `make data-sample` loads a fixed 14-day sample (committed under `tests/fixtures/`) for tests without network.

## 8. `platform/dashboard` (React + Vite + TS)

| View | Role | Shows |
|---|---|---|
| Grid overview | operator | Forecast bands (P10–P90) of solar and demand, surplus, risk, today's plan; approve button |
| Plan detail | operator | Per-plant limits by slot, fairness and expected revenue loss |
| Compliance | operator | Commanded vs measured output per plant; unacknowledged commands; security events |
| My plant | owner | Current limit, notices, output, lost revenue, fault alerts |
| My battery | owner | Plan, state of charge, expected and actual income |
| Admin | admin, installer | Plants, devices, commissioning with QR claim code |

Responsive (works at phone width). Accessible (keyboard, labels, contrast 4.5:1).

Acceptance:
- [ ] Each view renders with the 14-day fixture data; an operator can approve a plan end to end.

## 9. `sim/`

| Simulator | Behaviour |
|---|---|
| `fleet` | N plants (default 40: 10 ground-mounted 1–10 MW, 30 rooftop 250 kW–1 MW, some with batteries) placed near weather points; PV from irradiance with pvlib |
| `inverter_sunspec` | Modbus TCP / RTU SunSpec models 1, 103, 123 (+ 124 storage); output = min(available PV, limit), ramped; port `seed/c3_iot/simulator/sunspec_sim.py` (pymodbus 3.8.6) |
| `battery` | SoC, power limits, efficiency; follows setpoints |
| `device_emulator` | Python twin of the firmware (same checks, same topics), one process can run many devices |

Acceptance:
- [ ] `make up` with `SIM_FLEET=40` brings 40 emulated devices ONLINE within 60 s.

## 10. `infra/`

- `docker-compose.yml`: db, broker, mlflow, grafana, prometheus, api, bridge, scheduler, ingest, dashboard, c1, c2, c4, sim. Health checks on every service.
- `.env.example` lists every variable; `make certs` writes keys to `secrets/` (git-ignored).
- CI (GitHub Actions): lint, type-check, unit + contract tests on every PR; integration tests nightly.
