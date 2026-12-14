# ADR 0007: Contracts first: versioned JSON Schemas with generated models

Status: accepted · Date: 2026-12-12

## Context

Four parallel workstreams must not drift apart on message formats.

## Decision

All messages are JSON Schema (draft 2020-12) files in `shared/schemas/*.v1.json` with examples; Pydantic models are generated; contract tests validate both producers and consumers.

## Consequences

Breaking changes become visible in review. Cost: schema edits come before code edits.
