# ADR 0008: Docker Compose for all environments; no production deployment

Status: accepted · Date: 2026-12-12

## Context

This is a research prototype run on student laptops and demonstrated to a panel.

## Decision

One `docker-compose.yml` with profiles for dev, lab, eval and demo; no cloud hosting is assumed.

## Consequences

Simple, reproducible, free. Cost: no high availability; acceptable for the scope.
