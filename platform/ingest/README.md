# platform/ingest — public data into derived tables

```
uv run helios-ingest plants                                     # PUCSL plant list -> data/data/plants.csv
uv run helios-ingest dispatch --kind dayahead --start 2024-01-01 --end 2026-11-27 [--refetch-incomplete]
uv run helios-ingest weather --start 2024-01-01 --end 2026-11-27 [--leads 0,1,2]  # extends files, backfills new leads
make data          # offline: raw files -> data/derived/*.parquet (+ ingest_report.json)
make data-sample   # offline: tests/fixtures/sample_14d -> data/sample/
```

Downloads go one request at a time with a pause and back-off (public services). Raw files are
never edited by `build`; tables are upserted on their key, so re-runs never duplicate rows.

| Table | Key | Columns |
|---|---|---|
| `dispatch` | ts, kind, plant_id | ts (UTC), kind (actual / dayahead), plant_id, plant_or_source, energy_type, mw |
| `weather_forecast` | ts, point, issue_lead | ts (UTC, hour label as Open-Meteo), point, issue_lead (day0 / day1 / day2), 5 variables |
| `weather_actual` | ts, point | ts (UTC), point, 5 variables (ERA5) |
| `calendar` | date | date (local), weekday, weekend, holiday, holiday_name, poya, adjacent, outage, event |
| `pucsl_plants` | plant_id | plant_id, plant_name, complex, energy_type, category, capacity_mw |

Variables: shortwave_radiation (W/m², mean of the preceding hour), cloud_cover (%),
temperature_2m (°C), relative_humidity_2m (%), precipitation (mm).
Unusual days: `events.yaml`. Parquet stands in for the database until the team database exists.
