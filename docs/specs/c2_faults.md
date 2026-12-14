# Spec — C2 Curtailment-aware fault detection

Owner: GUNAWARDHANA R H I H (IT23634558) · Folder: `components/c2_faults/`

## Purpose

Detect and classify PV faults during both normal and curtailed operation, so that a deliberate
power reduction is never mistaken for a fault.

## Classes

`normal`, `partial_shading`, `pv_open_circuit`, `inverter_igbt_fault`, `feedback_sensor_fault`,
`power_tracking_controller_fault` (agreed with the supervisor: five faults).

## Research question and novelty

Using the active curtailment limit as an explicit model input, and evaluating under curtailed
operation and low-cost IoT data rates — which most PV fault-detection studies, assuming full-power
operation, do not address.

## Inputs and outputs

| Direction | What | Where |
|---|---|---|
| in (research) | GPVS-Faults (MPPT and IPPT modes), tropical rooftop shading dataset | `data/raw/` (downloaded by script) |
| in (live) | Telemetry windows incl. `active_limit_pct` | `telemetry` |
| out | Alerts with type, confidence, explanation | `fault_alerts`, schema `fault_alert.v1` |

## Modules

| Module | Spec |
|---|---|
| `datasets` | Download and load GPVS-Faults (Mendeley, CC BY 4.0) and the shading dataset; map labels to the six classes; record dataset version hash. |
| `windows` | Fixed-length windows (config) at the dataset's native rate and at IoT rate (resampled to the device telemetry interval). |
| `curtail_aug` | Build curtailed variants: apply power limits (e.g. 30–90 %) to normal and fault windows consistently with inverter behaviour (MPPT → IPPT); IPPT data from GPVS used as real curtailed examples. |
| `features` | Power-limit ratio (output ÷ min(available, limit)), phase balance, DC/AC consistency, DC voltage/current statistics, ripple, and others; all derived features documented. |
| `models` | `FaultClassifier` protocol: `fit(X, y)`, `predict_proba(X)`, `explain(X) -> list[Explanation]`, `name`. Models are plug-ins chosen by experiment (no model named in code). A "curtailment-unaware" variant (no limit input) is always trained as a baseline. |
| `explain` | Model-agnostic explainable-AI method producing the top contributing signals per alert in plain words. |
| `service` | FastAPI `POST /run/scan` (classify new windows since last run), `GET /health`. |
| `eval` | Stratified by class; split normal vs curtailed; native vs IoT rate. |

## Evaluation (thesis tables)

| Metric | Split |
|---|---|
| Accuracy, macro F1, per-class F1 | normal vs curtailed; native vs IoT rate |
| False-alarm rate | especially on curtailed normal data (the key claim) |
| Detection time | windows until first correct alert |
| Unaware vs aware | same model family with and without the limit input |

## Acceptance criteria

- [ ] `make eval C=c2 CONFIG=baseline` reproduces the tables from a clean checkout.
- [ ] Test: a normal window curtailed to 50 % is classified `normal` by the aware model in the fixture set.
- [ ] Every alert written to the DB validates against `fault_alert.v1` and includes an explanation.
- [ ] Train/test split never mixes windows from the same original recording across splits (leakage test).

## Out of scope

Hardware fault injection on real inverters.
