"""Parquet table store with upsert-on-key, so re-running a range never duplicates rows."""

from __future__ import annotations

import os
from pathlib import Path

import pandas as pd

# Primary key of each derived table (architecture §6; the DB tables in K3 use the same keys).
KEYS: dict[str, list[str]] = {
    "dispatch": ["ts", "kind", "plant_id"],
    "weather_actual": ["ts", "point"],
    "weather_forecast": ["ts", "point", "issue_lead"],
    "calendar": ["date"],
    "pucsl_plants": ["plant_id"],
}


def table_path(out_dir: Path, table: str) -> Path:
    return out_dir / f"{table}.parquet"


def read(out_dir: Path, table: str) -> pd.DataFrame:
    return pd.read_parquet(table_path(out_dir, table))


def upsert(df: pd.DataFrame, out_dir: Path, table: str) -> int:
    """Merge df into the table: new rows win on key clashes. Returns the table's row count.

    Written to a temp file then renamed, so a crash never leaves a half-written table.
    """
    key = KEYS[table]
    path = table_path(out_dir, table)
    if path.exists():
        df = pd.concat([pd.read_parquet(path), df], ignore_index=True)
    df = df.drop_duplicates(key, keep="last").sort_values(key).reset_index(drop=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".parquet.tmp")
    df.to_parquet(tmp, index=False)
    os.replace(tmp, path)
    return len(df)
