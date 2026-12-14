# ADR 0005: Research methods behind plug-in interfaces

Status: accepted · Date: 2026-12-12

## Context

The supervisor asked not to commit to specific models; methods must be chosen by experiment, and results must be comparable.

## Decision

Each component defines a protocol (`Forecaster`, `FaultClassifier`, `Scheduler`, anomaly `Detector`). Methods register by name and are selected in experiment configs. Baselines are always included.

## Consequences

Fair comparisons and easy swaps; no model name hard-wired in code. Cost: a little interface code up front.
