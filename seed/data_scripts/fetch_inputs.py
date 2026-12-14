"""
Downloads the other inputs Component 1 needs and joins everything into one training table.
Run it in the same folder as pucsl_gendata.py (it reads data/actual_by_source.csv).

    pip install requests pandas holidays
    python fetch_inputs.py weather   --start 2024-01-01 --end 2026-11-27   # archived forecasts + actual weather
    python fetch_inputs.py calendar  --start 2021-01-01 --end 2027-12-31   # holidays, Poya, weekends, outages
    python fetch_inputs.py pucsl     --start 2024-01-01 --end 2026-11-27   # daily plant energy/availability, unserved energy
    python fetch_inputs.py table                                            # -> data/training_table.csv

Sources
  * Open-Meteo Previous Runs API (forecasts as issued 0 and 1 day before; archived from Jan 2024)
  * Open-Meteo Historical Weather API (what actually happened; ERA5 reanalysis, a few days' delay)
  * holidays package (Sri Lanka public, bank and Poya holidays)
  * PUCSL GenData portal (daily statistics per plant, monthly unserved energy)
All are free; please keep the default pace.
"""
import argparse, os, time
from datetime import date, timedelta

import pandas as pd
import requests

OUT = "data"
UA = {"User-Agent": "SLIIT IT4010 research project (solar curtailment forecasting)"}
PREV_RUNS = os.environ.get("PREV_RUNS_URL", "https://previous-runs-api.open-meteo.com/v1/forecast")
ARCHIVE = os.environ.get("ARCHIVE_URL", "https://archive-api.open-meteo.com/v1/archive")
PUCSL = os.environ.get("PUCSL_URL", "https://gendata.pucsl.gov.lk")

# Points covering the main solar and demand areas. Edit freely (name: lat, lon).
POINTS = {
    "colombo": (6.93, 79.86), "gampaha": (7.09, 79.99), "kurunegala": (7.49, 80.36),
    "puttalam": (8.03, 79.83), "anuradhapura": (8.31, 80.40), "hambantota": (6.12, 81.12),
    "jaffna": (9.66, 80.02), "kandy": (7.29, 80.63),
}
WEATHER_VARS = ["shortwave_radiation", "cloud_cover", "temperature_2m", "relative_humidity_2m", "precipitation"]

# Island-wide outages to flag (add more as you find them; sources: news / PUCSL)
OUTAGE_DAYS = ["2023-12-09", "2025-02-09"]


def get(url, params, tries=5, timeout=120):
    for i in range(tries):
        try:
            r = requests.get(url, params=params, headers=UA, timeout=timeout)
            if r.status_code == 200:
                return r.json()
            print(f"  HTTP {r.status_code}: {r.text[:200]}")
            if r.status_code == 400:          # bad request: retrying will not help
                raise RuntimeError(r.text[:300])
        except requests.RequestException as e:
            print(f"  {type(e).__name__}, retrying")
        time.sleep(5 * (i + 1))
    raise RuntimeError(f"failed: {url}")


def chunks(start, end, days):
    d = date.fromisoformat(start)
    end = date.fromisoformat(end)
    while d <= end:
        e = min(d + timedelta(days=days - 1), end)
        yield d, e
        d = e + timedelta(days=1)


# ------------------------------------------------------------------ weather
def cmd_weather(a):
    os.makedirs(f"{OUT}/weather", exist_ok=True)
    fc_vars = [f"{v}_previous_day{k}" for v in WEATHER_VARS for k in (0, 1)]
    for name, (lat, lon) in POINTS.items():
        for kind, url, hourly in (("forecast", PREV_RUNS, fc_vars), ("actual", ARCHIVE, WEATHER_VARS)):
            f = f"{OUT}/weather/{kind}_{name}.csv"
            if os.path.exists(f) and not a.force:
                print(f"{f} exists, skipping")
                continue
            parts = []
            for s, e in chunks(a.start, a.end, 90):
                j = get(url, {"latitude": lat, "longitude": lon, "hourly": ",".join(hourly),
                              "start_date": str(s), "end_date": str(e), "timezone": "Asia/Colombo"})
                parts.append(pd.DataFrame(j["hourly"]))
                print(f"{kind:8} {name:12} {s} .. {e}")
                time.sleep(a.pause)
            df = pd.concat(parts).rename(columns={"time": "time_lk"})
            df.to_csv(f, index=False)
            print(f"  -> {f} ({len(df)} hours)")


# ------------------------------------------------------------------ calendar
def cmd_calendar(a):
    import holidays
    days = pd.date_range(a.start, a.end, freq="D")
    years = sorted(set(days.year))
    lk = holidays.country_holidays("LK", years=years, language="en_US")
    rows = []
    for d in days:
        name = lk.get(d.date())
        rows.append({
            "date": d.date(), "weekday": d.dayofweek, "is_weekend": d.dayofweek >= 5,
            "is_holiday": name is not None, "holiday_name": name or "",
            "is_poya": bool(name) and "poya" in name.lower(),
            "is_outage_day": str(d.date()) in OUTAGE_DAYS,
        })
    cal = pd.DataFrame(rows)
    # the day after / before a holiday often has low demand too
    cal["holiday_adjacent"] = cal["is_holiday"].shift(1, fill_value=False) | cal["is_holiday"].shift(-1, fill_value=False)
    os.makedirs(OUT, exist_ok=True)
    cal.to_csv(f"{OUT}/calendar.csv", index=False)
    print(f"{len(cal)} days, {cal.is_holiday.sum()} holidays -> {OUT}/calendar.csv")
    print("Check: school holidays and special events are NOT included; add them by hand if needed.")


# ------------------------------------------------------------------ PUCSL extras
def cmd_pucsl(a):
    os.makedirs(f"{OUT}/pucsl", exist_ok=True)

    def utc(d, end=False):
        t = pd.Timestamp(d).tz_localize("Asia/Colombo") + (pd.Timedelta(hours=23, minutes=59) if end else pd.Timedelta(0))
        return t.tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%S.000Z")

    rows = []
    for s, e in chunks(a.start, a.end, 31):
        j = get(f"{PUCSL}/api/daily-generation-statistics",
                {"dateAggregation": "day", "from": utc(s), "to": utc(e, True)})
        rows += j.get("data", [])
        print(f"daily stats {s} .. {e}: {len(j.get('data', []))} rows")
        time.sleep(a.pause)
    d = pd.DataFrame(rows)
    if len(d):
        d["date_lk"] = pd.to_datetime(d["reportDate"], utc=True).dt.tz_convert("Asia/Colombo").dt.date
        d.to_csv(f"{OUT}/pucsl/daily_plant_stats.csv", index=False)
        print(f"  -> {OUT}/pucsl/daily_plant_stats.csv (energy MWh and available capacity per plant per day)")

    j = get(f"{PUCSL}/api/system-unserved-energy", {"dateAggregation": "month", "from": utc(a.start), "to": utc(a.end, True)})
    pd.DataFrame(j.get("data", [])).to_csv(f"{OUT}/pucsl/unserved_energy_monthly.csv", index=False)
    print(f"  -> {OUT}/pucsl/unserved_energy_monthly.csv (monthly only)")


# ------------------------------------------------------------------ training table
def cmd_table(a):
    gen = pd.read_csv(f"{OUT}/actual_by_source.csv", parse_dates=["timestamp_lk"]).set_index("timestamp_lk")
    cols = {c.lower(): c for c in gen.columns}
    rooftop = [c for c in gen.columns if "rooftop" in c.lower()]
    solar = [c for c in gen.columns if "solar" in c.lower() and c not in rooftop]
    bess = [c for c in gen.columns if "bess" in c.lower()]
    sources = [c for c in gen.columns if c != "total_generation_mw"]

    t = pd.DataFrame(index=gen.index)
    t["rooftop_solar_mw"] = gen[rooftop].sum(axis=1) if rooftop else 0.0
    t["ground_solar_mw"] = gen[solar].sum(axis=1) if solar else 0.0
    t["bess_mw"] = gen[bess].sum(axis=1) if bess else 0.0        # negative = charging
    # demand = all generation (incl. rooftop estimate); battery charging is load, so it is already
    # counted correctly when the negative BESS values are included in the sum
    t["demand_mw"] = gen[sources].sum(axis=1)
    t["grid_demand_mw"] = t["demand_mw"] - t["rooftop_solar_mw"]          # what the grid itself must supply
    for c in sources:
        t["gen_" + c.lower().replace(" ", "_").replace("(", "").replace(")", "").replace(".", "")] = gen[c]

    # weather: hourly -> 15 min (interpolated), one set of columns per point
    for kind in ("forecast", "actual"):
        for name in POINTS:
            f = f"{OUT}/weather/{kind}_{name}.csv"
            if not os.path.exists(f):
                continue
            w = pd.read_csv(f, parse_dates=["time_lk"]).set_index("time_lk")
            w = w[~w.index.duplicated()].sort_index()
            w = w.resample("15min").interpolate(limit=4)
            w.columns = [f"{kind}_{name}_{c}" for c in w.columns]
            t = t.join(w, how="left")

    cal_f = f"{OUT}/calendar.csv"
    if os.path.exists(cal_f):
        cal = pd.read_csv(cal_f, parse_dates=["date"]).set_index("date")
        t["_date"] = t.index.normalize()
        t = t.join(cal.drop(columns=["holiday_name"]), on="_date").drop(columns="_date")

    # simple time features
    t["hour"] = t.index.hour + t.index.minute / 60
    t["day_of_year"] = t.index.dayofyear
    t["month"] = t.index.month

    t.round(3).to_csv(f"{OUT}/training_table.csv")
    print(f"{len(t)} rows x {t.shape[1]} columns -> {OUT}/training_table.csv")
    print(f"period {t.index.min()} to {t.index.max()}")
    missing = t.filter(like="forecast_").isna().mean().mean() if any(c.startswith("forecast_") for c in t) else 1
    print(f"share of rows without weather forecast: {missing:.0%} (forecast archive starts Jan 2024)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for n in ("weather", "calendar", "pucsl"):
        p = sub.add_parser(n)
        p.add_argument("--start", required=True)
        p.add_argument("--end", required=True)
        p.add_argument("--pause", type=float, default=1.0)
        p.add_argument("--force", action="store_true", help="download again even if the file exists")
    sub.add_parser("table")
    a = ap.parse_args()
    {"weather": cmd_weather, "calendar": cmd_calendar, "pucsl": cmd_pucsl, "table": cmd_table}[a.cmd](a)


if __name__ == "__main__":
    main()
