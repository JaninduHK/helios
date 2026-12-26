"""Open-Meteo weather: archived forecasts by lead (previous-runs API) and actuals (ERA5 archive).

Ported from seed/data_scripts/fetch_inputs.py. Raw layout unchanged:
<data>/weather/{forecast,actual}_<point>.csv with naive Asia/Colombo `time_lk`, hourly.
Forecast columns: <var> (Open-Meteo "previous_day0") and <var>_previous_day<k> for k = 1, 2.
Hourly values are labelled by the hour as Open-Meteo gives them (radiation = mean of the preceding
hour); aligning them to 15-min slots is the consumer's job.

Label offset: Open-Meteo's hours are whole UTC hours, but Sri Lanka is UTC+5:30. With
timezone=Asia/Colombo it labels 00:00 UTC as 05:00 local (really 05:30), so every `time_lk` is
30 minutes early (checked 2026-12-19 against timezone=GMT: 43 of 43 hours, both APIs). The raw
files keep Open-Meteo's labels; `_read` corrects them when building the tables.
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable, Iterator
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pandas as pd

from helios_common.log import get_logger
from helios_ingest.http import get_json

PREV_RUNS = os.environ.get("PREV_RUNS_URL", "https://previous-runs-api.open-meteo.com/v1/forecast")
ARCHIVE = os.environ.get("ARCHIVE_URL", "https://archive-api.open-meteo.com/v1/archive")
VARS = ["shortwave_radiation", "cloud_cover", "temperature_2m", "relative_humidity_2m",
        "precipitation"]
LABEL_OFFSET = pd.Timedelta(minutes=30)  # true local time = time_lk + 30 min (see module docstring)
log = get_logger("ingest", "ingest.weather")
Fetch = Callable[[str, dict[str, Any] | None], Any]


def _chunks(start: date, end: date, days: int) -> Iterator[tuple[date, date]]:
    d = start
    while d <= end:
        e = min(d + timedelta(days=days - 1), end)
        yield d, e
        d = e + timedelta(days=1)


def lead_column(var: str, k: int) -> str:
    """Column name Open-Meteo returns for `<var>_previous_day<k>` (day0 comes back unsuffixed)."""
    return var if k == 0 else f"{var}_previous_day{k}"


def _fetch_range(fetch: Fetch, url: str, lat: float, lon: float, hourly: list[str], start: date,
                 end: date, pause: float, sleep: Callable[[float], None]) -> pd.DataFrame | None:
    parts = []
    for a, b in _chunks(start, end, 90):
        j = fetch(url, {"latitude": lat, "longitude": lon, "hourly": ",".join(hourly),
                        "start_date": str(a), "end_date": str(b), "timezone": "Asia/Colombo"})
        parts.append(pd.DataFrame(j["hourly"]).rename(columns={"time": "time_lk"}))
        sleep(pause)
    return pd.concat(parts, ignore_index=True) if parts else None


def download(data_dir: Path, points: dict[str, list[float]], start: date, end: date, *,
             leads: tuple[int, ...] = (0, 1, 2), pause: float = 1.0, fetch: Fetch | None = None,
             sleep: Callable[[float], None] = time.sleep) -> list[Path]:
    """Fetch forecast (by lead) and actual hourly weather per point, 90-day chunks.

    Idempotent and incremental:
      * a lead column missing from an existing file (e.g. day2 added later) is fetched for the
        file's whole range and merged in;
      * the file is then extended from its last saved day + 1.
    Overlapping hours are de-duplicated (newest wins). Returns the files changed.
    """
    fetch = fetch or (lambda url, params: get_json(url, params))
    out = data_dir / "weather"
    out.mkdir(parents=True, exist_ok=True)
    fc_req = {lead_column(v, k): f"{v}_previous_day{k}" for v in VARS for k in leads}
    changed = []
    for name, (lat, lon) in points.items():
        for kind, url, cols in (("forecast", PREV_RUNS, fc_req), ("actual", ARCHIVE,
                                                                   {v: v for v in VARS})):
            f = out / f"{kind}_{name}.csv"
            old = pd.read_csv(f) if f.exists() else None
            touched = False
            if old is not None and len(old):
                missing = [req for col, req in cols.items() if col not in old.columns]
                if missing:
                    lo = pd.Timestamp(old["time_lk"].min()).date()
                    hi = pd.Timestamp(old["time_lk"].max()).date()
                    add = _fetch_range(fetch, url, lat, lon, missing, lo, hi, pause, sleep)
                    if add is not None:
                        old = old.drop(columns=[c for c in add.columns if c != "time_lk"
                                                and c in old.columns])
                        old = old.merge(add, on="time_lk", how="left")
                        touched = True
                s = max(start, pd.Timestamp(old["time_lk"].max()).date() + timedelta(days=1))
            else:
                s = start
            ext = _fetch_range(fetch, url, lat, lon, list(cols.values()), s, end, pause, sleep)
            if ext is None and not touched:
                continue
            frames = [x for x in (old, ext) if x is not None]
            new = pd.concat(frames, ignore_index=True)
            new = new.drop_duplicates("time_lk", keep="last").sort_values("time_lk")
            new.to_csv(f, index=False)
            changed.append(f)
            log.info("weather saved", extra={"extra_fields": {"file": f.name, "hours": len(new)}})
    return changed


def _read(f: Path) -> pd.DataFrame:
    df = pd.read_csv(f)
    t = pd.to_datetime(df.pop("time_lk")).dt.tz_localize("Asia/Colombo")  # no DST in Sri Lanka
    df.insert(0, "ts", t.dt.tz_convert("UTC") + LABEL_OFFSET)
    df.insert(1, "point", f.stem.split("_", 1)[1])
    return df


def build_actual(data_dir: Path) -> pd.DataFrame:
    """weather_actual rows: ts (UTC), point, VARS."""
    files = sorted((data_dir / "weather").glob("actual_*.csv"))
    if not files:
        return pd.DataFrame(columns=["ts", "point", *VARS])
    df = pd.concat([_read(f) for f in files], ignore_index=True)[["ts", "point", *VARS]]
    return df.astype(dict.fromkeys(VARS, "float64"))


def build_forecast(data_dir: Path) -> pd.DataFrame:
    """weather_forecast rows: ts (UTC), point, issue_lead (day0/day1/day2...), VARS.

    One row per lead so leads can be chosen without renaming columns. Rows where the lead has no
    values at all (day1 before the archive's second day) are dropped.
    """
    files = sorted((data_dir / "weather").glob("forecast_*.csv"))
    if not files:
        return pd.DataFrame(columns=["ts", "point", "issue_lead", *VARS])
    wide = pd.concat([_read(f) for f in files], ignore_index=True)
    found = sorted({int(c.rsplit("_previous_day", 1)[1]) for c in wide.columns
                    if "_previous_day" in c} | {0})
    leads = []
    for k in found:
        cols = {lead_column(v, k): v for v in VARS if lead_column(v, k) in wide.columns}
        lead = f"day{k}"
        part = wide[["ts", "point", *cols]].rename(columns=cols)
        part.insert(2, "issue_lead", lead)
        leads.append(part.dropna(subset=list(cols.values()), how="all"))
    return pd.concat(leads, ignore_index=True)[["ts", "point", "issue_lead", *VARS]]
