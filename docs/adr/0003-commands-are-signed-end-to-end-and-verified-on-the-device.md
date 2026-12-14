# ADR 0003: Commands are signed end to end and verified on the device

Status: accepted · Date: 2026-12-12

## Context

Channel security alone does not protect against a compromised broker or cloud account, and the research claims on-device verification.

## Decision

Every limit and battery command is signed with ECDSA P-256 by the bridge (operations key) over a canonical string; the device verifies signature, freshness, replay, bounds, rate, schedule consistency and an anomaly score before acting.

## Consequences

Defence in depth and a measurable research contribution. Cost: canonical-string discipline across Python and C++ (shared test vectors).
