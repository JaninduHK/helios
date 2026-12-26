"""Installed solar capacity per local day, used to normalise the solar target (scope.md §1).

Rule (confirmed 2026-12-17, anchor date moved 2026-12-19):
  * Published anchors (CEB digests, 2.7 GW at the end of March 2026).
  * From `envelope_from` (first month of the PUCSL rooftop series): capacity follows the running
    maximum of the monthly P99 of observed solar output, scaled so the last anchor is matched.
  * Before that: straight line between anchors, ending at the envelope's first value.

Two versions (scope.md §1, 2026-12-19):
  * `daily_capacity`  the capacity as seen afterwards; only for scoring (nMAE normaliser).
  * `known_capacity`  what was known on a date: the value of the last completed month. Forecasts
                      use only this one.
"""

from __future__ import annotations

from typing import Any

import pandas as pd


def monthly_envelope(solar_mw: pd.Series, quantile: float) -> pd.Series:
    """Running max of the monthly P99 output (MW); monsoon dips are not read as lost capacity."""
    local = solar_mw.copy()
    local.index = local.index.tz_convert("Asia/Colombo").tz_localize(None)
    return local.resample("MS").quantile(quantile).dropna().cummax()


def daily_capacity(solar_mw: pd.Series, cfg: dict[str, Any], start: str, end: str) -> pd.Series:
    """Installed solar MW for each local date in [start, end] (index: datetime64 dates)."""
    anchors = {pd.Timestamp(str(k)): float(v) for k, v in cfg["anchors_mw"].items()}
    env_from = pd.Timestamp(str(cfg["envelope_from"]))
    env = monthly_envelope(solar_mw[solar_mw.index >= env_from.tz_localize("Asia/Colombo")],
                           cfg["envelope_quantile"])
    last_anchor = max(a for a in anchors if a >= env_from)
    scale = anchors[last_anchor] / env.asof(last_anchor)
    env_cap = env * scale
    # envelope values sit at mid-month, the line ends where the envelope starts
    points = {a: v for a, v in anchors.items() if a < env_from}
    points.update({m + pd.Timedelta(days=14): v for m, v in env_cap.items()})
    s = pd.Series(points).sort_index()
    days = pd.date_range(start, end, freq="D")
    out = s.reindex(s.index.union(days)).interpolate("time").ffill().bfill()
    return out.reindex(days).rename("capacity_mw")


def known_capacity(solar_mw: pd.Series, cfg: dict[str, Any], daily: pd.Series) -> pd.Series:
    """Capacity known on each local date: frozen at the last completed month.

    From the second envelope month on: that month's envelope value (it needs the whole month, so
    it exists only once the month is over). Earlier: the published-anchor line at the end of the
    previous month. The scale to the last published anchor is one constant for all months; it
    cancels out of every MW forecast."""
    env_from = pd.Timestamp(str(cfg["envelope_from"]))
    env = monthly_envelope(solar_mw[solar_mw.index >= env_from.tz_localize("Asia/Colombo")],
                           cfg["envelope_quantile"])
    anchors = {pd.Timestamp(str(k)): float(v) for k, v in cfg["anchors_mw"].items()}
    last = max(a for a in anchors if a >= env_from)
    env_cap = env * anchors[last] / env.asof(last)
    prev_month = (daily.index.to_period("M") - 1).to_timestamp()
    out = env_cap.reindex(prev_month, method="ffill").to_numpy().copy()
    early = prev_month < env_from
    ends = (prev_month + pd.offsets.MonthEnd(0))[early]
    out[early] = daily.reindex(ends).bfill().fillna(daily.iloc[0]).to_numpy()
    return pd.Series(out, index=daily.index, name="capacity_known_mw")
