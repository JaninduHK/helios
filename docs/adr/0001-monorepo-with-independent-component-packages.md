# ADR 0001: Monorepo with independent component packages

Status: accepted · Date: 2026-12-12

## Context

Four students each own one research component that is assessed separately, but the platform must integrate them.

## Decision

One Git monorepo with a uv workspace. Each component (`components/c1..c4`) is its own package with its own tests and `eval/`. Components never import each other; they share only `shared/` (schemas, common utilities).

## Consequences

One place for CI, schemas and integration tests; each member's work stays clearly attributable. Cost: discipline needed to keep boundaries (enforced by an import-linter rule in CI).
