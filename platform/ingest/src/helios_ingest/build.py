"""Build all derived tables from raw files and write a per-run quality report (offline step)."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd

from helios_common.clock import now
from helios_ingest import calendar, pucsl, store, weather

SLOTS_PER_DAY = 96


def dispatch_quality(df: pd.DataFrame) -> dict[str, Any]:
    """Missing slots vs a full local-day grid, duplicate keys, negative values (BESS excluded)."""
    if df.empty:
        return {"rows": 0}
    local = df["ts"].dt.tz_convert("Asia/Colombo")
    days = pd.Index(local.dt.date.unique())
    present = df["ts"].nunique()
    neg = df[(df["mw"] < 0) & (df["energy_type"] != "BESS")]
    return {
        "rows": len(df), "first": str(df["ts"].min()), "last": str(df["ts"].max()),
        "local_days": len(days), "missing_slots": len(days) * SLOTS_PER_DAY - present,
        "duplicate_keys": int(df.duplicated(store.KEYS["dispatch"]).sum()),
        "negative_values": len(neg), "plants": int(df["plant_id"].nunique()),
        "unknown_plants": int(df["energy_type"].isna().sum()),
    }


def build_all(data_dir: Path, out_dir: Path, cal_start: date, cal_end: date,
              events: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Upsert every table that has raw input; return and save a run report (ingest_report.json)."""
    report: dict[str, Any] = {"run_at": now().isoformat(), "data_dir": str(data_dir), "tables": {}}
    plants = pucsl.read_plants(data_dir)
    report["tables"]["pucsl_plants"] = {"rows": store.upsert(plants, out_dir, "pucsl_plants")}

    for kind in pucsl.KINDS:
        df = pucsl.build_dispatch(data_dir, kind, plants)
        if df.empty:
            report["tables"][f"dispatch[{kind}]"] = {"rows": 0, "note": "no raw files"}
            continue
        q = dispatch_quality(df)
        q["days_without_values"] = pucsl.days_without_values(data_dir, kind)
        q["table_rows_after"] = store.upsert(df, out_dir, "dispatch")
        report["tables"][f"dispatch[{kind}]"] = q

    for table, fn in (("weather_actual", weather.build_actual),
                      ("weather_forecast", weather.build_forecast)):
        df = fn(data_dir)
        if df.empty:
            report["tables"][table] = {"rows": 0, "note": "no raw files"}
            continue
        key = store.KEYS[table]
        report["tables"][table] = {
            "rows": len(df), "points": int(df["point"].nunique()),
            "first": str(df["ts"].min()), "last": str(df["ts"].max()),
            "duplicate_keys": int(df.duplicated(key).sum()),
            "nan_cells": int(df.drop(columns=key).isna().sum().sum()),
            "table_rows_after": store.upsert(df, out_dir, table)}

    cal = calendar.build_calendar(cal_start, cal_end,
                                  calendar.load_events() if events is None else events)
    report["tables"]["calendar"] = {"rows": store.upsert(cal, out_dir, "calendar"),
                                    "holidays": int(cal["holiday"].sum()),
                                    "poya": int(cal["poya"].sum())}
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "ingest_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
