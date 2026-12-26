# Simulated plant fleet

`make fleet` writes `data/derived/plants.parquet`: the `plants` table of
[docs/architecture.md](../../docs/architecture.md) §6, plus `weather_point` and `tariff_lkr_per_kwh`.
Everything is set in [fleet.yaml](fleet.yaml); the same seed always gives the same fleet.

The plants are invented (10 ground-mounted 1–10 MW, 30 rooftop 250 kW–1 MW). Replace the table with
the real register when it arrives; readers do not change. Components read the table, never this code.

A second fleet, `data/derived/plants_rooftop_heavy.parquet` (77 plants, 47.2 MW, 85 % rooftop by
capacity), is written for sensitivity runs (`variants` in fleet.yaml).

Still to do: PV output per plant and the battery simulator.
