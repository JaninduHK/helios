# ADR 0006: Simulated clock and simulators behind real interfaces

Status: accepted · Date: 2026-12-12

## Context

Plant-level data and real inverters may not be available; demos and tests must replay specific days quickly.

## Decision

`helios_common.clock` supports real and simulated time (start + speed). Simulators (fleet, SunSpec inverter, battery, device emulator) use the same protocols as the real things (Modbus, MQTT).

## Consequences

The whole system runs on a laptop without hardware; real devices drop in without code changes. Cost: simulators must be kept faithful (validated against the lab device).
