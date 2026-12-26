"""Data quality checks for the raw dispatch and weather files (milestone M0).

Each function returns plain DataFrames so they can be tested and written to CSV/markdown.
"Slot present" means at least one plant reported a value for that 15-min slot.
"""

from __future__ import annotations

import pandas as pd

SLOTS_PER_DAY = 96
SOLAR_GROUPS = ("solar_ground", "solar_rooftop")
NIGHT_HOURS_LOCAL = set(range(20, 24)) | set(range(0, 5))


def expected_slots(first_day: pd.Timestamp, last_day: pd.Timestamp) -> pd.DatetimeIndex:
    """All UTC slot starts for local days first_day..last_day inclusive."""
    start = pd.Timestamp(first_day.date(), tz="Asia/Colombo")
    end = pd.Timestamp(last_day.date(), tz="Asia/Colombo") + pd.Timedelta(days=1)
    return pd.date_range(start, end, freq="15min", inclusive="left").tz_convert("UTC")


def missing_by_month(long: pd.DataFrame) -> pd.DataFrame:
    """Per local month: expected slots, present slots, missing slots, empty value cells."""
    days = pd.to_datetime(long["source_file"])
    grid = expected_slots(days.min(), days.max())
    present = pd.DatetimeIndex(long.loc[long["mw"].notna(), "ts"].unique())
    g = pd.DataFrame({"ts": grid})
    g["present"] = g["ts"].isin(present)
    g["month"] = g["ts"].dt.tz_convert("Asia/Colombo").dt.strftime("%Y-%m")
    out = g.groupby("month").agg(expected=("ts", "size"), present=("present", "sum"))
    out["missing"] = out["expected"] - out["present"]
    loc_month = long["ts"].dt.tz_convert("Asia/Colombo").dt.strftime("%Y-%m")
    out["empty_cells"] = long["mw"].isna().groupby(loc_month).sum().reindex(out.index).fillna(0)
    return out.astype(int)


def partial_days(long: pd.DataFrame) -> pd.DataFrame:
    """Local days with fewer than 96 slots carrying any value."""
    v = long[long["mw"].notna()]
    per_day = v.groupby("source_file")["ts"].nunique()
    all_days = pd.Index(sorted(long["source_file"].unique()))
    per_day = per_day.reindex(all_days, fill_value=0)
    bad = per_day[per_day < SLOTS_PER_DAY]
    return bad.rename("slots_with_values").rename_axis("local_day").reset_index()


def duplicates(long: pd.DataFrame) -> int:
    return int(long.duplicated(["ts", "plant_id"]).sum())


def plant_coverage(long: pd.DataFrame, plants: pd.DataFrame) -> pd.DataFrame:
    """Per plant: first/last slot with a value, count, min, max, negatives, above capacity."""
    meta = ["plant_id", "plant_name", "energy_type", "capacity_mw"]
    v = long.loc[long["mw"].notna(), ["ts", "plant_id", "mw"]].merge(
        plants[meta], on="plant_id", how="left")
    v["neg"] = (v["mw"] < 0) & (v["energy_type"] != "BESS")
    v["over_cap"] = (v["capacity_mw"] > 0) & (v["mw"] > 1.05 * v["capacity_mw"])
    out = v.groupby(["plant_id", "plant_name", "energy_type"], dropna=False).agg(
        first=("ts", "min"), last=("ts", "max"), n=("mw", "size"), min_mw=("mw", "min"),
        max_mw=("mw", "max"), mean_mw=("mw", "mean"), capacity_mw=("capacity_mw", "first"),
        negatives=("neg", "sum"), above_capacity=("over_cap", "sum"))
    return out.reset_index()


def solar_at_night(wide: pd.DataFrame, threshold_mw: float = 1.0) -> pd.DataFrame:
    """Slots where a solar group reports more than threshold between 20:00 and 05:00 local."""
    hours = wide.index.tz_convert("Asia/Colombo").hour
    night = wide[[h in NIGHT_HOURS_LOCAL for h in hours]]
    cols = [c for c in SOLAR_GROUPS if c in wide.columns]
    rows = [{"group": c, "slots": int((night[c] > threshold_mw).sum()),
             "max_mw": float(night[c].max()) if len(night) else 0.0} for c in cols]
    return pd.DataFrame(rows)


def weather_quality(df: pd.DataFrame) -> pd.DataFrame:
    """Per point: range, missing hours vs a full hourly grid, and NaN share per variable."""
    rows = []
    for point, g in df.groupby("point"):
        grid = pd.date_range(g["ts"].min(), g["ts"].max(), freq="h")
        row = {"point": point, "first": g["ts"].min(), "last": g["ts"].max(), "hours": len(g),
               "missing_hours": len(grid.difference(pd.DatetimeIndex(g["ts"]))),
               "duplicate_hours": int(g["ts"].duplicated().sum())}
        for c in g.columns.difference(["ts", "point"]):
            row[f"nan_{c}"] = int(g[c].isna().sum())
        rows.append(row)
    return pd.DataFrame(rows)


def weather_impossible(df: pd.DataFrame) -> pd.DataFrame:
    """Counts of physically impossible values (negative radiation, cloud outside 0-100, ...)."""
    rules = {"shortwave_radiation": (0, 1400), "cloud_cover": (0, 100),
             "relative_humidity_2m": (0, 100), "temperature_2m": (5, 45), "precipitation": (0, 300)}
    rows = []
    for c in df.columns.difference(["ts", "point"]):
        base = c.removesuffix("_day0").removesuffix("_day1")
        if base in rules:
            lo, hi = rules[base]
            rows.append({"column": c, "below": int((df[c] < lo).sum()),
                         "above": int((df[c] > hi).sum())})
    return pd.DataFrame(rows)
