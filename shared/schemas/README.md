# Message contracts (v1)

JSON Schema draft 2020-12. Every message has `"v": 1`. Examples in `examples/` validate against
their schema (contract tests must keep it that way). Pydantic models are generated from these files
with `make models`; never edit the generated models.

| Schema | Topic / place | Producer → consumer |
|---|---|---|
| `hello.v1.json` | `devices/<id>/hello` | device → bridge |
| `telemetry.v1.json` | `devices/<id>/telemetry` | device → bridge |
| `ack.v1.json` | `devices/<id>/ack` | device → bridge |
| `security_event.v1.json` | `devices/<id>/security` | device → bridge |
| `limit_command.v1.json` | `devices/<id>/cmd/limit` | bridge → device |
| `battery_command.v1.json` | `devices/<id>/cmd/battery` | bridge → device |
| `forecast.v1.json` | `forecasts` table, API | C1 → C4, dashboard |
| `forecast_scenarios.v1.json` | storage / API not fixed yet (with C1-5) | C1 → C4 |
| `allocation_plan.v1.json` | `curtailment_plans` + `allocations`, API | C1 → bridge, dashboard |
| `notice.v1.json` | `notices` table, API | C1 → owners, C4 |
| `fault_alert.v1.json` | `fault_alerts` table, API | C2 → dashboard |

`devices/<id>/status` is a plain retained string, `online` or `offline` (LWT), not JSON.

## Signing

Algorithm: ECDSA P-256 with SHA-256 over the UTF-8 canonical string; signature DER-encoded, then
base64 (standard alphabet, with padding) in `sig`. The bridge holds the private operations key; devices
hold the public key(s) by `key_id`.

**Limit command canonical string**

```
v1|{cmd_id}|{device_id}|{limit_pct}|{start}|{end}|{issued_at}|{seq}|{priority}|{key_id}
```

Integers are written in base 10 with no padding or sign; `priority` is `normal` or `emergency`.

**Battery command canonical string**

```
slots_text   = ";".join(f"{start},{charge_kw:.3f},{discharge_kw:.3f}" for each slot, in order)
slots_sha256 = lowercase hex SHA-256 of slots_text
canonical    = v1b|{cmd_id}|{device_id}|{slots_sha256}|{start}|{end}|{issued_at}|{seq}|{priority}|{key_id}
```

`examples/signing_test_vectors.json` gives the exact canonical strings and signatures for the two
example commands, made with the **test** key in `examples/test_ops_signing.*.pem`. Python
(`helios_common.signing`), the device emulator and the firmware must all reproduce these byte for
byte and verify the signatures. The test key must never be used outside tests.

## Device checks (in order, first failure wins)

`wrong_device` → `bad_signature` → `stale_or_future` (|now − issued_at| > 300 s) → `replay`
(seq ≤ last accepted) → `out_of_range` → `bad_window` (end ≤ start or end in the past) →
`too_long` (> 12 h unless emergency) → `rate_limit` (< 60 s since last normal command) →
`off_schedule` (far from stored day-ahead plan, unless emergency) → `anomaly` (score above threshold).
A re-delivery of the last accepted command (same `cmd_id` and `seq`) is acknowledged with
`accepted: true, reason: "duplicate"` and not applied again.

## Best-effort plans

In `allocation_plan.v1`, optional `insufficient: true` means some slot needs a larger cut than the
plants can give; `shortfall_mw` in that slot is the missing MW. The limits are still valid. Readers
should show the flag to the operator. Absent = the plan meets the cut.

## Versioning

Additive, optional fields may be added to v1. Anything else (renaming, removing, changing meaning or
the canonical string) needs a `*.v2.json`, and both versions are accepted during the change.
