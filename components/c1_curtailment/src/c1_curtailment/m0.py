"""Milestone M0: data quality report and example-week plots.

Writes everything to eval/out/m0/: data_quality.md, CSV tables and PNG figures.
Usage: python -m c1_curtailment.m0 [config.yaml]
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from c1_curtailment import plots, quality, settings
from c1_curtailment.data import raw, tables
from helios_common.config import repo_root


def sunniest_week(wide: pd.DataFrame, cal: pd.DataFrame) -> pd.Timestamp:
    """Local start date of the 7-day window with most solar energy, avoiding event days."""
    w = wide[wide["solar_rooftop"].notna()] if "solar_rooftop" in wide else wide
    solar = w.filter(like="solar_").sum(axis=1)
    daily = solar.groupby(solar.index.tz_convert("Asia/Colombo").date).sum() / 4  # MWh
    events = set(cal.loc[cal["event"] != "", "date"])
    daily = daily[[d not in events for d in daily.index]]
    daily.index = pd.to_datetime(daily.index)
    roll = daily.rolling("7D").sum()
    full = roll[daily.rolling("7D").count() == 7]
    return full.idxmax() - pd.Timedelta(days=6)


def _md(df: pd.DataFrame) -> str:
    return df.to_markdown(index=False) if len(df) else "_none_"


def run(cfg: dict[str, Any]) -> Path:
    c1 = settings.load()
    ddir = settings.data_dir()
    out = settings.OUT_DIR / "m0"
    out.mkdir(parents=True, exist_ok=True)
    plants = raw.load_plants(ddir)

    shown = ddir.relative_to(repo_root()) if ddir.is_relative_to(repo_root()) else ddir.name
    lines = ["# M0 data quality report", "", f"Data folder: `{shown}`", ""]  # no local paths
    wide = None
    for kind in cfg["dispatch_kinds"]:
        try:
            long = raw.load_dispatch(ddir, kind)
        except FileNotFoundError:
            lines += [f"## Dispatch `{kind}`", "", f"**Not downloaded** (no `raw/{kind}/`).", ""]
            continue
        long = raw.add_source_group(long, plants, c1["source_groups"])
        cov = quality.plant_coverage(long, plants)
        miss = quality.missing_by_month(long)
        part = quality.partial_days(long)
        w = raw.wide_by_group(long)
        night = quality.solar_at_night(w)
        unmapped = sorted(long.loc[long["group"] == "other", "energy_type"].dropna().unique())
        for name, df in [("plant_coverage", cov), ("missing_by_month", miss.reset_index()),
                         ("partial_days", part)]:
            df.to_csv(out / f"{kind}_{name}.csv", index=False)
        v = long[long["mw"].notna()]
        lines += [
            f"## Dispatch `{kind}`", "",
            f"- Files (local days): {long['source_file'].nunique()} "
            f"({long['source_file'].min()} to {long['source_file'].max()})",
            f"- Slots with values: {v['ts'].min()} to {v['ts'].max()} (UTC)",
            f"- Rows: {len(long):,}; empty `mw` cells: {int(long['mw'].isna().sum()):,}",
            f"- Duplicate (ts, plant) rows: {quality.duplicates(long)}",
            f"- Plants reporting: {long['plant_id'].nunique()}; source groups: "
            f"{', '.join(sorted(long['group'].unique()))}",
            f"- Energy types not mapped to a group: {unmapped or 'none'}", "",
            "### Missing 15-min slots per month (local)", "", _md(miss.reset_index()), "",
            "### Days with fewer than 96 slots", "", _md(part), "",
            "### Per plant", "",
            "Negatives exclude BESS; above capacity means > 105 % of `capacity_data`.", "",
            _md(cov.assign(first=cov["first"].dt.strftime("%Y-%m-%d %H:%M"),
                           last=cov["last"].dt.strftime("%Y-%m-%d %H:%M"),
                           mean_mw=cov["mean_mw"].round(1))), "",
            "### Solar reported at night (20:00-05:00 local, > 1 MW)", "", _md(night), "",
        ]
        if kind == "actual":
            wide = w

    for kind in ("forecast", "actual"):
        try:
            wx = raw.load_weather(ddir, kind)
        except FileNotFoundError:
            lines += [f"## Weather `{kind}`", "", "**Not downloaded.**", ""]
            continue
        wq = quality.weather_quality(wx)
        wq.to_csv(out / f"weather_{kind}_quality.csv", index=False)
        lines += [f"## Weather `{kind}` (hourly, {wx['point'].nunique()} points)", "",
                  _md(wq.assign(first=wq["first"].dt.strftime("%Y-%m-%d %H:%M"),
                                last=wq["last"].dt.strftime("%Y-%m-%d %H:%M"))), "",
                  "Impossible values:", "", _md(quality.weather_impossible(wx)), ""]

    figs = []
    if wide is not None:
        days = wide.index.tz_convert("Asia/Colombo")
        cal = tables.read("calendar")
        cal = cal[(cal["date"] >= days.min().date()) & (cal["date"] <= days.max().date())]
        for key, spec in cfg["weeks"].items():
            if spec == "auto":
                s = sunniest_week(wide, cal)
                spec = {"start": s.strftime("%Y-%m-%d"), "days": 7,
                        "title": f"Sunniest event-free week with rooftop data ({s:%d %b %Y})"}
            p = plots.week_plot(wide, str(spec["start"]), spec["days"], spec["title"],
                                out / f"week_{key}.png",
                                [(str(a), str(b), c) for a, b, c in spec.get("shade", [])])
            figs.append(p)
        lines += ["## Figures", ""] + [f"![{p.stem}]({p.name})" for p in figs]

    report = out / "data_quality.md"
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report


def main(argv: list[str]) -> None:
    default = settings.COMPONENT_DIR / "eval/configs/m0_data_check.yaml"
    path = Path(argv[1]) if len(argv) > 1 else default
    with open(path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    sys.stdout.write(f"{run(cfg)}\n")


if __name__ == "__main__":
    main(sys.argv)
