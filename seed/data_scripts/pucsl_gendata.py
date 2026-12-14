"""
Download Sri Lanka power dispatch data from the PUCSL GenData portal
(https://gendata.pucsl.gov.lk), the public "Electricity Dispatch Data" dashboard.

What you get (15-minute resolution, from 2021 onward):
  * actual dispatch of every power plant / source in MW  (incl. Rooftop Solar estimate, wind, solar, hydro, coal, oil, BESS)
  * day-ahead dispatch schedule in MW                      (the NSO/CEB plan made the day before)
  * plant list with energy type and category

Usage (run on your own computer, Python 3.9+):
    pip install requests pandas
    python pucsl_gendata.py plants
    python pucsl_gendata.py download --start 2024-01-01 --end 2026-11-27            # actual dispatch
    python pucsl_gendata.py download --start 2024-01-01 --end 2026-11-27 --kind dayahead
    python pucsl_gendata.py build                                                     # -> CSV tables

Downloads one day per request, saves each day to data/raw/<kind>/<date>.csv and skips days already
saved, so you can stop and re-run any time. Each request takes about 4-20 s; one year is about 1-2 h.
Please keep the default pace (one request at a time, short pause) - it is a public service.
"""
import argparse, json, os, sys, time
from datetime import date, datetime, timedelta, timezone

import pandas as pd
import requests

BASE = "https://gendata.pucsl.gov.lk"
LK = timezone(timedelta(hours=5, minutes=30))
KINDS = {
    #  kind       endpoint                       timestamp key       value key
    "actual":   ("/api/actual-system-dispatch", "reportTimestamp", "dispatchValueInMW"),
    "dayahead": ("/api/day-ahead-dispatch",     "reportTimeStamp", "powerInMw"),
}
HEADERS = {"User-Agent": "SLIIT IT4010 research project (solar curtailment forecasting)"}
OUT = "data"


def get_json(base, path, params=None, tries=5, timeout=120):
    for i in range(tries):
        try:
            r = requests.get(base + path, params=params, headers=HEADERS, timeout=timeout)
            if r.status_code == 200:
                return r.json()
            print(f"  HTTP {r.status_code}, retrying")
        except requests.RequestException as e:
            print(f"  {type(e).__name__}, retrying")
        time.sleep(5 * (i + 1))
    raise RuntimeError(f"failed after {tries} tries: {path} {params}")


def utc_iso(d, hh, mm):
    """Sri Lanka local time -> the UTC ISO string the portal expects."""
    return datetime(d.year, d.month, d.day, hh, mm, tzinfo=LK).astimezone(timezone.utc) \
        .strftime("%Y-%m-%dT%H:%M:%S.000Z")


# ---------------------------------------------------------------- plants
def cmd_plants(a):
    data = get_json(a.base, "/api/metadata/power-plants")["data"]
    rows, seen = [], set()
    for p in data:
        if p["id"] in seen:
            continue
        seen.add(p["id"])
        cx = p.get("powerPlantComplex") or {}
        et = cx.get("energyType") or {}
        rows.append({
            "plant_id": p["id"], "plant_name": p.get("name"), "complex": cx.get("name"),
            "energy_type": et.get("name"), "category": (et.get("energyTypeCategory") or {}).get("name"),
            "is_renewable": et.get("isRenewable"), "technology": p.get("technology"),
            "fuel": p.get("fuelUsed"), "plant_type": p.get("plantType"),
            "capacity_data": json.dumps(p.get("capacityData")),
        })
    os.makedirs(OUT, exist_ok=True)
    pd.DataFrame(rows).to_csv(f"{OUT}/plants.csv", index=False)
    print(f"{len(rows)} plants -> {OUT}/plants.csv")


# ---------------------------------------------------------------- download
def cmd_download(a):
    path, ts_key, val_key = KINDS[a.kind]
    folder = f"{OUT}/raw/{a.kind}"
    os.makedirs(folder, exist_ok=True)
    d, end = date.fromisoformat(a.start), date.fromisoformat(a.end)
    while d <= end:
        f = f"{folder}/{d}.csv"
        if os.path.exists(f):
            d += timedelta(days=1)
            continue
        t0 = time.time()
        params = {"dateAggregation": a.agg, "from": utc_iso(d, 0, 0), "to": utc_iso(d, 23, 59)}
        try:
            rows = get_json(a.base, path, params).get("data", [])
        except RuntimeError as e:
            print(f"{d}: SKIPPED ({e})")
            d += timedelta(days=1)
            continue
        df = pd.DataFrame([{"timestamp_utc": r.get(ts_key), "plant_id": r.get("powerPlantId"),
                            "mw": r.get(val_key)} for r in rows])
        df.to_csv(f, index=False)
        filled = int(df["mw"].notna().sum()) if len(df) else 0
        print(f"{d}: {len(df)} rows, {filled} with values ({time.time() - t0:.0f} s)")
        time.sleep(a.pause)
        d += timedelta(days=1)


# ---------------------------------------------------------------- build tables
def cmd_build(a):
    plants = pd.read_csv(f"{OUT}/plants.csv")
    for kind in KINDS:
        folder = f"{OUT}/raw/{kind}"
        if not os.path.isdir(folder):
            continue
        files = sorted(os.listdir(folder))
        parts = [pd.read_csv(f"{folder}/{f}") for f in files]
        parts = [p for p in parts if len(p)]
        if not parts:
            continue
        df = pd.concat(parts, ignore_index=True).dropna(subset=["mw"])
        df["timestamp_utc"] = pd.to_datetime(df["timestamp_utc"], utc=True)
        df["timestamp_lk"] = df["timestamp_utc"].dt.tz_convert("Asia/Colombo").dt.tz_localize(None)
        df = df.merge(plants[["plant_id", "plant_name", "energy_type", "category"]], on="plant_id", how="left")

        # 1) long table: one row per plant per 15 min
        df.to_csv(f"{OUT}/{kind}_by_plant.csv", index=False)
        # 2) wide table: one column per energy type + total generation (a proxy for system demand)
        wide = df.pivot_table(index="timestamp_lk", columns="energy_type", values="mw", aggfunc="sum")
        wide["total_generation_mw"] = wide.sum(axis=1)
        wide.round(2).to_csv(f"{OUT}/{kind}_by_source.csv")
        print(f"{kind}: {len(files)} days, {len(wide)} intervals, "
              f"{wide.index.min()} to {wide.index.max()}")
        print(f"   -> {OUT}/{kind}_by_plant.csv, {OUT}/{kind}_by_source.csv")
        # quick coverage check: days with fewer than 96 intervals
        per_day = wide.groupby(wide.index.date).size()
        short = per_day[per_day < 96]
        if len(short):
            print(f"   {len(short)} days have gaps (fewer than 96 intervals), e.g. {list(short.index[:5])}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", default=BASE, help=argparse.SUPPRESS)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("plants")
    d = sub.add_parser("download")
    d.add_argument("--start", required=True, help="YYYY-MM-DD (Sri Lanka date)")
    d.add_argument("--end", required=True, help="YYYY-MM-DD")
    d.add_argument("--kind", choices=KINDS, default="actual")
    d.add_argument("--agg", default="15min", choices=["15min", "30min", "day"])
    d.add_argument("--pause", type=float, default=1.0, help="seconds between requests")
    sub.add_parser("build")
    a = ap.parse_args()
    {"plants": cmd_plants, "download": cmd_download, "build": cmd_build}[a.cmd](a)


if __name__ == "__main__":
    main()
