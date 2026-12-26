"""Conformal calibration of forecast ranges (spec `calibrate`).

Method: conformalised quantile regression (CQR), one tail at a time, per group.

On a held-out calibration window (the `calib_days` before the test month), each model's
P10 and P90 are compared with the actuals:

    lower score = P10 - y      (> 0 means the actual fell below the range)
    upper score = y - P90      (> 0 means the actual rose above it)

For a tail probability a (0.1 for P10/P90) the adjustment is the conformal quantile of the
scores at level (1 - a)(1 + 1/n). The calibrated range is [P10 - adj_lo, P90 + adj_hi]; a
negative adjustment narrows the range. Treating each tail separately keeps both tails near
10 % even when errors are skewed (solar errors are). Groups (e.g. local hour, intraday lead)
are calibrated separately so coverage holds hour by hour, not only on average; a group with
fewer than `min_n` rows uses the all-rows adjustment.

Why conformal: it needs no assumption about the error distribution, works on top of any
forecaster, and its coverage guarantee only assumes the calibration window looks like the
test month.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd


def conformal_quantile(scores: np.ndarray, level: float) -> float:
    """The ceil((n+1)·level)-th smallest score (the finite-sample conformal quantile)."""
    s = np.sort(scores[~np.isnan(scores)])
    n = len(s)
    if n == 0:
        return 0.0
    k = math.ceil((n + 1) * level)
    return float(s[min(k, n) - 1])


@dataclass
class Adjustment:
    """Per-group shifts for one model's (lo, hi) quantile pair."""

    q_lo: float
    q_hi: float
    groups: list[str]
    table: pd.DataFrame  # index = group key(s); columns adj_lo, adj_hi, n
    adj_lo_all: float
    adj_hi_all: float

    def shifts(self, df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
        lo = np.full(len(df), self.adj_lo_all)
        hi = np.full(len(df), self.adj_hi_all)
        if self.groups and len(self.table):
            key = pd.MultiIndex.from_frame(df[self.groups]) if len(self.groups) > 1 \
                else pd.Index(df[self.groups[0]])
            t = self.table.reindex(key)
            lo = np.where(t["adj_lo"].isna(), lo, t["adj_lo"].to_numpy())
            hi = np.where(t["adj_hi"].isna(), hi, t["adj_hi"].to_numpy())
        return lo, hi


def fit(cal: pd.DataFrame, lo_col: str, hi_col: str, q_lo: float, q_hi: float,
        groups: list[str], min_n: int = 30) -> Adjustment:
    """Learn the adjustment from calibration rows that have `y`, `lo_col` and `hi_col`."""
    d = cal[[*groups, "y", lo_col, hi_col]].dropna()
    s_lo = (d[lo_col] - d["y"]).to_numpy()
    s_hi = (d["y"] - d[hi_col]).to_numpy()
    lvl_lo, lvl_hi = 1 - q_lo, q_hi  # 1 - tail probability
    all_lo, all_hi = conformal_quantile(s_lo, lvl_lo), conformal_quantile(s_hi, lvl_hi)
    rows = []
    if groups and len(d):
        d = d.assign(_slo=s_lo, _shi=s_hi)
        for k, g in d.groupby(groups):
            if len(g) >= min_n:
                rows.append({**dict(zip(groups, k if isinstance(k, tuple) else (k,),
                                        strict=True)),
                             "adj_lo": conformal_quantile(g["_slo"].to_numpy(), lvl_lo),
                             "adj_hi": conformal_quantile(g["_shi"].to_numpy(), lvl_hi),
                             "n": len(g)})
    table = pd.DataFrame(rows).set_index(groups) if rows else pd.DataFrame(
        columns=["adj_lo", "adj_hi", "n"])
    return Adjustment(q_lo, q_hi, groups, table, all_lo, all_hi)


def apply(df: pd.DataFrame, lo_col: str, mid_col: str, hi_col: str, adj: Adjustment,
          lower_bound: float | None = None) -> tuple[pd.Series, pd.Series]:
    """Calibrated (lo, hi), kept on the right side of the P50 and above `lower_bound`."""
    a_lo, a_hi = adj.shifts(df)
    lo = df[lo_col].to_numpy() - a_lo
    hi = df[hi_col].to_numpy() + a_hi
    mid = df[mid_col].to_numpy()
    lo, hi = np.minimum(lo, mid), np.maximum(hi, mid)  # NaN stays NaN
    if lower_bound is not None:
        lo, hi = np.maximum(lo, lower_bound), np.maximum(hi, lower_bound)
    return pd.Series(lo, index=df.index), pd.Series(hi, index=df.index)


def coverage(y: pd.Series, lo: pd.Series, hi: pd.Series) -> float:
    ok = y.notna() & lo.notna() & hi.notna()
    return float(100 * ((y[ok] >= lo[ok]) & (y[ok] <= hi[ok])).mean()) if ok.any() else np.nan
