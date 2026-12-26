"""Read the ingest tables (architecture §6) that C1 consumes. C1 never writes them.

Until the database exists the tables are parquet files in the derived folder.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from c1_curtailment import settings

C1_INPUTS = ("dispatch", "weather_forecast", "weather_actual", "calendar", "pucsl_plants",
             "plants", "plants_rooftop_heavy")


def read(table: str, derived: Path | None = None) -> pd.DataFrame:
    if table not in C1_INPUTS:
        raise ValueError(f"C1 does not read table {table!r}")
    path = (derived or settings.derived_dir()) / f"{table}.parquet"
    if not path.exists():
        raise FileNotFoundError(f"{path} missing: run `make data` (or `make data-sample`), and "
                                "`make fleet` for the plants table")
    return pd.read_parquet(path)
