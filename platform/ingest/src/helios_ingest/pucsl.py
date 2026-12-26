"""PUCSL GenData (https://gendata.pucsl.gov.lk): plants, actual and day-ahead 15-min dispatch.

Ported from seed/data_scripts/pucsl_gendata.py. Raw layout is unchanged so existing downloads
are reused: <data>/plants.csv and <data>/raw/<kind>/<YYYY-MM-DD>.csv (one local day per file).
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Iterator
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pandas as pd

from helios_common.log import get_logger
from helios_common.slots import local_day_bounds
from helios_ingest.http import FetchError, get_json

BASE = "https://gendata.pucsl.gov.lk"
# kind -> (endpoint, timestamp key, value key); the two endpoints spell the keys differently
KINDS: dict[str, tuple[str, str, str]] = {
    "actual": ("/api/actual-system-dispatch", "reportTimestamp", "dispatchValueInMW"),
    "dayahead": ("/api/day-ahead-dispatch", "reportTimeStamp", "powerInMw"),
}
SLOTS_PER_DAY = 96
log = get_logger("ingest", "ingest.pucsl")
Fetch = Callable[[str, dict[str, Any] | None], Any]


def _utc_iso(t: pd.Timestamp) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def _days(start: date, end: date) -> Iterator[date]:
    d = start
    while d <= end:
        yield d
        d += timedelta(days=1)


def download_plants(data_dir: Path, fetch: Fetch | None = None, base: str = BASE) -> Path:
    """Plant list with energy type -> <data>/plants.csv (overwritten: it is small metadata)."""
    fetch = fetch or (lambda url, params: get_json(url, params))
    rows, seen = [], set()
    for p in fetch(base + "/api/metadata/power-plants", None)["data"]:
        if p["id"] in seen:
            continue
        seen.add(p["id"])
        cx = p.get("powerPlantComplex") or {}
        et = cx.get("energyType") or {}
        rows.append({
            "plant_id": p["id"], "plant_name": p.get("name"), "complex": cx.get("name"),
            "energy_type": et.get("name"),
            "category": (et.get("energyTypeCategory") or {}).get("name"),
            "is_renewable": et.get("isRenewable"), "technology": p.get("technology"),
            "fuel": p.get("fuelUsed"), "plant_type": p.get("plantType"),
            "capacity_data": json.dumps(p.get("capacityData")),
        })
    data_dir.mkdir(parents=True, exist_ok=True)
    path = data_dir / "plants.csv"
    pd.DataFrame(rows).to_csv(path, index=False)
    return path


def _read_day(path: Path) -> pd.DataFrame:
    """One raw day file; an empty file (PUCSL returned no rows) reads as zero rows."""
    try:
        return pd.read_csv(path, dtype={"plant_id": "Int64", "mw": "float64"})
    except pd.errors.EmptyDataError:
        return pd.DataFrame(columns=["timestamp_utc", "plant_id", "mw"])


def is_complete(path: Path) -> bool:
    """A day file is complete when all 96 slots carry at least one value."""
    df = _read_day(path)
    return bool(len(df)) and df.loc[df["mw"].notna(), "timestamp_utc"].nunique() >= SLOTS_PER_DAY


def download_dispatch(data_dir: Path, kind: str, start: date, end: date, *,
                      refetch_incomplete: bool = False, pause: float = 1.0,
                      fetch: Fetch | None = None, base: str = BASE,
                      sleep: Callable[[float], None] = time.sleep) -> list[date]:
    """Fetch one local day per request into raw/<kind>/<day>.csv; skip days already saved.

    With refetch_incomplete, days saved with fewer than 96 filled slots are fetched again
    (e.g. a day downloaded before PUCSL had published all of it). Returns the days fetched.
    """
    fetch = fetch or (lambda url, params: get_json(url, params))
    path_, ts_key, val_key = KINDS[kind]
    folder = data_dir / "raw" / kind
    folder.mkdir(parents=True, exist_ok=True)
    fetched = []
    for d in _days(start, end):
        f = folder / f"{d}.csv"
        if f.exists() and not (refetch_incomplete and not is_complete(f)):
            continue
        a, b = local_day_bounds(d)
        params = {"dateAggregation": "15min", "from": _utc_iso(pd.Timestamp(a)),
                  "to": _utc_iso(pd.Timestamp(b) - pd.Timedelta(minutes=1))}
        try:
            rows = fetch(base + path_, params).get("data", [])
        except FetchError as e:
            log.warning("day skipped", extra={"extra_fields": {"day": str(d), "error": str(e)}})
            continue
        df = pd.DataFrame([{"timestamp_utc": r.get(ts_key), "plant_id": r.get("powerPlantId"),
                            "mw": r.get(val_key)} for r in rows],
                          columns=["timestamp_utc", "plant_id", "mw"])
        df.to_csv(f, index=False)
        log.info("day saved", extra={"extra_fields": {"kind": kind, "day": str(d), "rows": len(df),
                                                      "filled": int(df["mw"].notna().sum())}})
        fetched.append(d)
        sleep(pause)
    return fetched


def days_without_values(data_dir: Path, kind: str) -> list[str]:
    """Local days whose raw file exists but holds no values (PUCSL returned nothing yet)."""
    out = []
    for f in sorted((data_dir / "raw" / kind).glob("*.csv")):
        if _read_day(f)["mw"].notna().sum() == 0:
            out.append(f.stem)
    return out


def read_plants(data_dir: Path) -> pd.DataFrame:
    """plants.csv -> pucsl_plants table; capacity_mw parsed from capacity_data where numeric."""
    p = pd.read_csv(data_dir / "plants.csv")
    p["capacity_mw"] = pd.to_numeric(p["capacity_data"], errors="coerce")
    cols = ["plant_id", "plant_name", "complex", "energy_type", "category", "capacity_mw"]
    return p[cols]


def build_dispatch(data_dir: Path, kind: str, plants: pd.DataFrame,
                   start: date | None = None, end: date | None = None) -> pd.DataFrame:
    """Raw day files -> dispatch rows: ts (UTC), kind, plant_id, plant_or_source, energy_type, mw.

    Rows without a value are dropped (a missing value is a missing row, counted by quality checks).
    """
    files = sorted((data_dir / "raw" / kind).glob("*.csv"))
    files = [f for f in files if (start is None or date.fromisoformat(f.stem) >= start)
             and (end is None or date.fromisoformat(f.stem) <= end)]
    parts = [_read_day(f) for f in files]
    parts = [p for p in parts if len(p)]
    if not parts:
        return pd.DataFrame(columns=["ts", "kind", "plant_id", "plant_or_source", "energy_type",
                                     "mw"])
    df = pd.concat(parts, ignore_index=True).dropna(subset=["mw", "plant_id"])
    df["ts"] = pd.to_datetime(df.pop("timestamp_utc"), utc=True)
    df["kind"] = kind
    df = df.merge(plants[["plant_id", "plant_name", "energy_type"]], on="plant_id", how="left")
    df = df.rename(columns={"plant_name": "plant_or_source"})
    df["plant_id"] = df["plant_id"].astype("int64")
    return df[["ts", "kind", "plant_id", "plant_or_source", "energy_type", "mw"]]
