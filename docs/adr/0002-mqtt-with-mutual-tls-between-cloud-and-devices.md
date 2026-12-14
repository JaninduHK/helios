# ADR 0002: MQTT with mutual TLS between cloud and devices

Status: accepted · Date: 2026-12-12

## Context

Devices sit on many sites behind NAT, send frequent telemetry and must receive commands; device identity is a research claim.

## Decision

Eclipse Mosquitto with TLS only (port 8883), client certificates required, certificate CN used as the MQTT username, per-device ACLs on `devices/<id>/...`.

## Consequences

Light on the ESP32, works behind NAT, identity enforced by the broker. Cost: certificate management (`pki/`, `make certs`).
