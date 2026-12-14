# ADR 0004: PostgreSQL with TimescaleDB as the single database

Status: accepted · Date: 2026-12-12

## Context

The platform stores relational data (plants, devices, plans) and large time series (telemetry, dispatch, forecasts).

## Decision

PostgreSQL 16 with the TimescaleDB extension; time-series tables are hypertables; each service owns its tables and has its own DB role.

## Consequences

One system to run and back up; SQL for both kinds of data. Cost: services must respect table ownership (enforced by grants).
