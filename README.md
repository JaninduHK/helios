# HELIOS — Proportional Solar Curtailment Platform

**H**armonised **E**nergy **L**imiting through **I**ntelligent **O**ptimisation of **S**olar

Final-year research project · SLIIT IT4010 · Project R27-IT-031

---

## The problem

On low-demand days — weekends, public holidays and Poya days — Sri Lanka's midday solar generation
can exceed what the grid can safely absorb. Today the usual response is blunt: whole plants are
switched off, often the largest ones first. This is unfair to the plants that are shut down, wastes
clean energy, and gives owners little warning. The controls used are also hard to secure, and
fault-detection methods assume plants run at full power.

## Our solution

HELIOS turns an uncertain forecast of surplus solar into a **fair percentage limit for every plant**,
and applies those limits through a **low-cost, secure IoT controller** fitted to existing inverters.
Around this core, it detects faults correctly while plants are curtailed, and helps battery owners
earn more by storing energy that would otherwise be curtailed.

```text
 Forecast surplus  ──►  Allocate fair limits  ──►  Apply securely on site  ──►  Monitor and optimise
   (with ranges)          (% per plant)              (signed commands)           (faults, batteries)
```

1. **Forecast** solar and demand 36 hours ahead, as a range (P10 / P50 / P90), not a single number.
2. **Decide** how much generation must be reduced in each 15-minute slot, at a chosen level of risk.
3. **Share** that reduction across plants fairly, so that lost revenue is spread evenly instead of
   falling on a few plants.
4. **Apply** each plant's limit through a device on its inverter that checks every command itself and
   rejects forged, replayed or abnormal ones.
5. **Watch** the plants: tell a genuine fault apart from a deliberate power reduction.
6. **Plan** batteries so that they have room to store curtailed solar and sell it in the higher-paid
   evening window.

## The four research components

Each component is a separate package with its own tests and evaluation, owned and assessed per member.

| | Component | Owner | Research contribution |
|---|---|---|---|
| **C1** | Forecast-driven fair curtailment | KARANAYAKA J.H. | Turns probabilistic national forecasts into fair, revenue-aware percentage limits for ground-mounted and rooftop plants, without needing a detailed network model |
| **C2** | Curtailment-aware fault detection | GUNAWARDHANA R H I H | Uses the active limit as a model input, so a curtailed plant is not mistaken for a faulty one; evaluated at low-cost IoT data rates |
| **C3** | Secure IoT inverter controller | UMAMAHESAN T | An ESP32-S3 retrofit device that verifies every command on the device: signature, freshness, replay, range, rate, consistency with the day-ahead plan, and an on-device anomaly score |
| **C4** | Smart battery scheduling | ATHURALIYA R K | Battery scheduling designed for Sri Lanka's 2026 feed-in tariffs and export cap, using curtailment notices to keep storage free in advance |

Detailed specifications: [`docs/specs/`](docs/specs/).

## Architecture

![HELIOS architecture](docs/img/architecture.png)

A set of small services sits around one database. Everything that reaches a device goes through a
bridge and a mutual-TLS MQTT broker.

- **Cloud platform:** REST API (FastAPI), scheduler, data ingest, and a web dashboard with views for
  grid operators, plant owners and installers.
- **Data:** PostgreSQL with TimescaleDB. Each service owns and writes only its own tables.
- **Devices:** an ESP32-S3 (or a Python emulator) at each inverter, talking SunSpec over Modbus TCP
  or RS-485.
- **Simulators:** a plant fleet, a SunSpec inverter, a battery and an attacker, so the whole system
  runs on one laptop without hardware.

### How the parts connect

| Flow | What happens |
|---|---|
| **Day-ahead planning** | At 18:00 the platform ingests weather and dispatch data, forecasts the next 36 h, computes the required reduction and drafts a per-plant plan for the operator to approve. Re-planned every 15 minutes during the day. |
| **Applying a limit** | The bridge signs one command per device. The device verifies it, writes the limit to the inverter and acknowledges. It releases the limit by itself when the window ends, even if it is offline. |
| **Fault detection** | Devices send telemetry every 5 s, including the active limit. The fault classifier reads windows of telemetry and raises alerts with a confidence and a plain-words explanation. |
| **Battery re-planning** | Every 15 minutes the battery planner re-solves the schedule from the newest forecast, notices, tariffs and state of charge. The schedule is sent to the device as a signed command. |
| **Device commissioning** | An admin registers a device and gets a one-time claim code. The installer scans it to link the device to a plant. The device then connects with its own certificate. |

## Security by design

Security is part of the research claim (C3), so it is on from the start rather than added later.

- **Mutual TLS** on the broker: every device has its own certificate, and access rules let it use only
  its own topics.
- **End-to-end signed commands** (ECDSA P-256): the device checks the signature itself, so a
  compromised broker cannot command an inverter.
- **Checks in a fixed order on the device**, each with a reason code reported back. See
  [`shared/schemas/README.md`](shared/schemas/README.md).
- **Safe defaults:** when in doubt the device holds its last good limit, and it never jumps to an
  untrusted value.
- **Lab only:** nothing connects to the real grid. Attack tests run only against emulators and our
  own lab devices.

## Data sources

| Source | Used for |
|---|---|
| [PUCSL GenData portal](https://gendata.pucsl.gov.lk/) | 15-minute national dispatch by plant and source; day-ahead schedule |
| [Open-Meteo](https://open-meteo.com/) | Archived and live weather forecasts; observed weather |
| Sri Lankan holiday calendar | Public, bank and Poya holidays |
| GPVS-Faults dataset and a tropical rooftop shading dataset | Training and evaluating fault detection |
| PUCSL feed-in tariff decision (August 2026) | Tariffs, the 17:30–21:30 priority window and the export cap |

When plant-level data is not available, a simulated plant fleet built from PUCSL capacity figures is
used instead, behind the same interface.

## Technology

| Area | Choice |
|---|---|
| Services and research | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, paho-mqtt v2 |
| Research libraries | scikit-learn, PyTorch, Pyomo + HiGHS, Gymnasium, pvlib, MLflow |
| Data | PostgreSQL 16 + TimescaleDB, pandas, Parquet |
| Messaging | Eclipse Mosquitto 2 with mutual TLS |
| Firmware | ESP32-S3, PlatformIO, mbedTLS, Modbus RTU / TCP |
| Dashboard | React + Vite + TypeScript |
| Delivery | uv workspaces, Docker Compose, GitHub Actions |

Specific forecasting, fault-detection and scheduling models are **not fixed in advance**. Each
method sits behind a plug-in interface and is chosen by experiment against fixed baselines.

## Repository

| Path | Contents |
|---|---|
| [`docs/specs/`](docs/specs/) | One specification per component, plus the platform spec |
| [`docs/adr/`](docs/adr/) | Architecture decision records |
| [`docs/CHANGELOG.md`](docs/CHANGELOG.md) | Completed work, one line per task |
| [`shared/schemas/`](shared/schemas/) | Versioned JSON Schemas for every message, with examples and signing test vectors |
| [`seed/`](seed/) | Earlier tested prototypes: IoT starter kit, battery starter kit, data download scripts |
| `project.yaml` | Shared settings: ports, time slots, tariffs, weather points |

Planned layout as the platform is built: `shared/helios_common/` (common library),
`platform/` (API, bridge, scheduler, ingest, database, broker, dashboard), `components/c1…c4/`,
`sim/` and `infra/`.

## Status

The design, the message contracts and tested prototypes are in place. The platform is being built in
this order:

1. Foundation: repository, tooling, Docker Compose, certificates
2. Contracts: generated models, database migrations, contract tests
3. Simulators: inverter, device, fleet, battery
4. A thin end-to-end slice, from forecast to a limit on an emulated device
5. The four components in parallel, from baselines to research methods, each with its evaluation
6. Integration tests and a demonstration scenario (a sunny Poya day replayed at 60× speed)

## Running the prototypes

The seed prototypes can be tried now. See [`seed/README.md`](seed/README.md) for details.

```bash
# Battery scheduling: compare strategies over 60 simulated days
cd seed/c4_battery
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python run_compare.py --days 60 --replan 4
```

```bash
# SunSpec inverter simulator over Modbus TCP
pip install "pymodbus[serial]==3.8.6"
python seed/c3_iot/simulator/sunspec_sim.py --tcp --port 5020
```

## Team

| Member | Component |
|---|---|
| KARANAYAKA J.H. | C1 · Forecast-driven fair curtailment |
| GUNAWARDHANA R H I H | C2 · Curtailment-aware fault detection |
| UMAMAHESAN T | C3 · Secure IoT inverter controller |
| ATHURALIYA R K | C4 · Smart battery scheduling |

Sri Lanka Institute of Information Technology (SLIIT) · IT4010 Research Project · 2026
