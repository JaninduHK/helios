# Spec — C3 Secure IoT inverter controller

Owner: UMAMAHESAN T (IT23624962) · Folder: `components/c3_iot/`
Also owns: `platform/broker`, `platform/bridge`, `pki/`. Seed: `seed/c3_iot/` (tested end to end except firmware compile).

## Purpose

A low-cost retrofit controller that applies curtailment limits (and battery setpoints) to existing
inverters and rejects malicious or abnormal commands, verifying each command on the device itself.

## Research question and novelty

Combining cryptographic checks with schedule-consistency and on-device ML anomaly detection, while
still accepting genuine emergency commands — unlike schemes that rely on channel security and new
standards-compliant inverters.

## Device identity and lifecycle

- `device_id = "dev-" + eFuse MAC (12 hex, upper case)`; certificate CN = `device_id`.
- Lifecycle: REGISTERED (admin) → COMMISSIONED (claim code links plant) → ONLINE (hello received).
- `hello` carries firmware version and the inverter's SunSpec Model 1 data (maker, model, serial) and rated W.

## Firmware (`firmware/`, ESP32-S3, PlatformIO)

| Module | Spec |
|---|---|
| `sunspec` | Discover "SunS" at 40000; models 1, 103, 123 (+124 storage). Read W, Hz, voltages, DC; write WMaxLimPct (with scale factor), WMaxLim_Ena, RvrtTms. Modbus TCP and RTU (RS-485, DE/RE on GPIO4, Serial1 RX18/TX17). |
| `net` | Wi-Fi, NTP (and DS3231 RTC if fitted), MQTT over TLS with client cert, LWT on `status`. |
| `verifier` | Checks in this order, first failure wins, each with a reason code: `wrong_device`, `bad_signature`, `stale_or_future` (±300 s), `replay` (seq ≤ last, persisted in NVS), `out_of_range`, `bad_window`, `too_long` (>12 h unless `priority=emergency`), `rate_limit` (≥60 s between normal commands), `off_schedule` (deviates from stored day-ahead plan beyond tolerance unless emergency), `anomaly` (score above threshold). |
| `anomaly` | Lightweight on-device model scoring each command against recent command history and telemetry; trained on the host, exported to C (library chosen by experiment). |
| `schedule` | Stores limit and battery schedules (≤ 36 h) in NVS; applies at slot boundaries; releases limits at window end even offline. |
| `failsafe` | States: NORMAL, HOLD (attack detected: keep last good limit), OFFLINE (no broker: follow stored schedule, then 100 %), FAULT (inverter not answering: report, retry). |
| tests | `pio test -e native` for verifier and state machine with the shared test vectors in `shared/schemas/examples/`. |

## Device emulator (`device_emulator/`, Python)

Same topics, same checks, same reason codes as the firmware, implemented with `helios_common.signing`;
talks Modbus to `sim/inverter_sunspec`. Many devices per process. Used by integration tests and demos.

## Cloud side

Bridge and broker: see `docs/specs/platform.md` §3 and §5. PKI (`pki/`): `make certs` creates CA,
broker, bridge, device and ops-signing keys (EC P-256); `rotate_ops_key.sh` adds a new `key_id` and
devices accept both during rotation.

## Attack simulator (`attack_sim/`)

Scenarios, each with expected device reaction:

| Attack | Expected |
|---|---|
| Replay of a captured command | `replay` |
| Forged signature / wrong key | `bad_signature` |
| Tampered field after signing | `bad_signature` |
| Old or future timestamp | `stale_or_future` |
| Limit 0 % for 24 h (non-emergency) | `too_long` |
| Command flood | `rate_limit` |
| Valid signature but far from day-ahead plan | `off_schedule` or `anomaly` |
| Slow drift of limits over hours | `anomaly` |
| Spoofed publish on another device's topic | refused by broker ACL |
| Connection without certificate | refused by broker |
| Genuine emergency command | **accepted** |

## Evaluation (thesis tables)

Attack detection rate, false rejections of genuine commands, added latency (command publish → inverter
write), setpoint accuracy, CPU / RAM / flash use on the ESP32-S3; each on emulator and on hardware.

## Acceptance criteria

- [ ] All attack scenarios produce the expected reaction on the emulator (automated) and on the ESP32 (scripted run, logged).
- [ ] Firmware native tests pass using shared test vectors; canonical strings match Python byte for byte.
- [ ] Device releases a limit at window end with the broker stopped (test).
- [ ] Added latency p95 < 2 s on the LAN.
