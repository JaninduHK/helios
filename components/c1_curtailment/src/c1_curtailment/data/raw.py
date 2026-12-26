"""Read downloaded PUCSL dispatch and Open-Meteo weather into tidy UTC frames.

Raw layout (from the seed download scripts):
  raw/<kind>/<YYYY-MM-DD>.csv   timestamp_utc, plant_id, mw    (one Sri Lankan day per file)
  plants.csv                    plant metadata incl. energy_type
  weather/forecast_<point>.csv  time_lk + <var> (issued same day) + <var>_previous_day1
  weather/actual_<point>.csv    time_lk + <var>   (ERA5 reanalysis)
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd


def load_plants(data_dir: Path) -> pd.DataFrame:
    p = pd.read_csv(data_dir / "plants.csv")
    p["capacity_mw"] = pd.to_numeric(p["capacity_data"], errors="coerce")
    return p


def load_dispatch(data_dir: Path, kind: str = "actual") -> pd.DataFrame:
    """Long table: ts (UTC), plant_id, mw, source_file. Rows with empty mw are kept (as NaN)."""
    folder = data_dir / "raw" / kind
    files = sorted(folder.glob("*.csv"))
    if not files:
        raise FileNotFoundError(f"no dispatch files in {folder}")
    parts = []
    for f in files:
        try:
            df = pd.read_csv(f, dtype={"plant_id": "Int64", "mw": "float64"})
        except pd.errors.EmptyDataError:  # PUCSL returned no rows for that day
            continue
        if len(df):
            parts.append(df.assign(source_file=f.stem))
    out = pd.concat(parts, ignore_index=True)
    out["ts"] = pd.to_datetime(out.pop("timestamp_utc"), utc=True)
    return out[["ts", "plant_id", "mw", "source_file"]]


def add_source_group(df: pd.DataFrame, plants: pd.DataFrame,
                     groups: dict[str, str]) -> pd.DataFrame:
    """Attach energy_type and our source group; unknown types map to 'other'."""
    out = df.merge(plants[["plant_id", "plant_name", "energy_type"]], on="plant_id", how="left")
    out["group"] = out["energy_type"].map(groups).fillna("other")
    return out


def wide_by_group(df: pd.DataFrame) -> pd.DataFrame:
    """One row per UTC slot, one MW column per source group (NaN-only groups stay NaN)."""
    return df.pivot_table(index="ts", columns="group", values="mw", aggfunc="sum", dropna=False,
                          min_count=1).sort_index()


def _local_hourly_to_utc(df: pd.DataFrame) -> pd.DataFrame:
    """time_lk is naive Asia/Colombo (no DST, so no ambiguity) -> aware UTC 'ts'.

    Open-Meteo's labels are 30 min early for a UTC+5:30 zone (see platform/ingest weather.py)."""
    t = pd.to_datetime(df.pop("time_lk")).dt.tz_localize("Asia/Colombo")
    df.insert(0, "ts", t.dt.tz_convert("UTC") + pd.Timedelta(minutes=30))
    return df


def load_weather(data_dir: Path, kind: str) -> pd.DataFrame:
    """Long-by-point weather. kind='forecast' renames columns to <var>_day0 / <var>_day1."""
    files = sorted((data_dir / "weather").glob(f"{kind}_*.csv"))
    if not files:
        raise FileNotFoundError(f"no weather/{kind}_*.csv in {data_dir}")
    parts = []
    for f in files:
        df = _local_hourly_to_utc(pd.read_csv(f))
        if kind == "forecast":
            df = df.rename(columns=lambda c: c.replace("_previous_day1", "_day1")
                           if c.endswith("_previous_day1") else (c if c == "ts" else c + "_day0"))
        df.insert(1, "point", f.stem.split("_", 1)[1])
        parts.append(df)
    return pd.concat(parts, ignore_index=True)
