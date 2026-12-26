"""Walk-forward backtest of registered forecasters (spec `eval`, scope.md §2-3).

For each test month: fit on every issue row whose target slot was already observed at the
month's first issue time (expanding window from the data start; unusable days left out:
outage, and for solar also forced curtailment and rooftop data gaps), then forecast the month.
Issue rows are built by `issue` so no forecast can see data from after its issue time.

With a `calibration:` section (C1-2) each model is also calibrated per month: a second copy is
fitted on data before the calibration window (the `calib_days` before the month), predicts that
window, and the conformal adjustment learned there is applied to the month's ranges. The
calibrated version is reported as its own model, `<name>+cal` (same P50, new P10/P90).
"""

from __future__ import annotations

import time
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from c1_curtailment import calibrate, issue, metrics
from c1_curtailment.models import make
from c1_curtailment.models.base import qcol

CAL_SUFFIX = "+cal"


def months(start: pd.Timestamp, end: pd.Timestamp) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """Local calendar months covering [start, end), clipped to the window, as UTC bounds."""
    s, e = start.tz_convert("Asia/Colombo"), end.tz_convert("Asia/Colombo")
    edges = pd.date_range(s.normalize(), e, freq="MS")
    edges = edges.union(pd.DatetimeIndex([s, e]))
    edges = edges[(edges >= start) & (edges <= end)]
    return list(zip(edges[:-1].tz_convert("UTC"), edges[1:].tz_convert("UTC"), strict=True))


def forecasters_for(cfg: dict[str, Any], target: str, mode: str | None = None) -> list[Any]:
    """`forecasters:` is one list for all, a mapping target -> list, or target -> mode -> list
    (e.g. a slow model only day-ahead). With `mode` None, all modes' entries, each once."""
    f = cfg["forecasters"]
    f = f[target] if isinstance(f, dict) else f
    if not isinstance(f, dict):
        return list(f)
    if mode is not None:
        return list(f.get(mode, []))
    seen: dict[str, Any] = {}
    for entries in f.values():
        for e in entries:
            seen.setdefault(label(e), e)
    return list(seen.values())


def label(spec: str | dict[str, Any]) -> str:
    """Name of a config entry in the results: its `label`, else the forecaster's name. Labels let
    one config compare several settings of the same method."""
    return spec if isinstance(spec, str) else str(spec.get("label", spec["name"]))


def spec_for(cfg: dict[str, Any], target: str, name: str, mode: str | None = None,
             ) -> str | dict[str, Any]:
    """The full config entry (with its params) behind a result name."""
    return next((f for f in forecasters_for(cfg, target, mode) if label(f) == name), name)


def model_names(cfg: dict[str, Any], target: str, mode: str | None = None) -> list[str]:
    """Names as they appear in result columns, calibrated copies included."""
    base = [label(f) for f in forecasters_for(cfg, target, mode)]
    if not cfg.get("calibration"):
        return base
    return [n for b in base for n in (b, b + CAL_SUFFIX)]


def lead_band(lead_slots: pd.Series, upper: list[int]) -> pd.Series:
    """Intraday lead pooled into bands, e.g. upper = [4, 8, 16] slots -> 0-1 h, 1-2 h, 2-4 h."""
    edges = [0, *upper]
    labels = [f"{a / 4:g}-{b / 4:g} h" for a, b in zip(edges[:-1], edges[1:], strict=True)]
    return pd.cut(lead_slots, edges, labels=labels).astype(str)


@dataclass
class Result:
    test: pd.DataFrame  # scored issue rows of the test window, one P10/P50/P90 set per model
    calib: pd.DataFrame = field(default_factory=pd.DataFrame)  # calibration-window predictions
    calib_report: pd.DataFrame = field(default_factory=pd.DataFrame)  # per month and model
    seconds: dict[str, float] = field(default_factory=dict)  # fit + predict time, whole run


def _window(cfg: dict[str, Any], c1: dict[str, Any], window: tuple[str, str] | None,
            ) -> tuple[pd.Timestamp, pd.Timestamp, pd.Timestamp]:
    split = {**c1["split"], **cfg.get("data", {})}
    test_from, last = (window if window else (split["test_from"], split["end"]))

    def utc(d: Any) -> pd.Timestamp:
        return pd.Timestamp(str(d), tz="Asia/Colombo").tz_convert("UTC")

    return utc(split["start"]), utc(test_from), utc(last) + pd.Timedelta(days=1)


def _predict(name: Any, train: pd.DataFrame, rows: pd.DataFrame, quantiles: list[float],
             history: issue.History) -> tuple[str, pd.DataFrame]:
    spec = name if isinstance(name, dict) else {"name": name}
    f = make(spec["name"], **spec.get("params", {}))
    if hasattr(f, "use_history"):
        f.use_history(history)
    f.fit(train)
    return label(name), f.predict_quantiles(rows, quantiles)


def _put(df: pd.DataFrame, name: str, q: pd.DataFrame, quantiles: list[float]) -> None:
    df[name] = q[qcol(0.5)]
    for qq in quantiles:
        if abs(qq - 0.5) > 1e-9:
            df[f"{name}__{qcol(qq)}"] = q[qcol(qq)]


def run(st: pd.DataFrame, cfg: dict[str, Any], c1: dict[str, Any], target: str, mode: str,
        ) -> pd.DataFrame:
    """Test-window rows only (see `run_full`)."""
    return run_full(st, cfg, c1, target, mode).test


def run_full(st: pd.DataFrame, cfg: dict[str, Any], c1: dict[str, Any], target: str, mode: str,
             window: tuple[str, str] | None = None) -> Result:
    """Walk-forward over the test window (or `window` = (first, last) local dates)."""
    start, test_from, end = _window(cfg, c1, window)
    timing = {**c1["timing"], **cfg.get("timing", {})}
    pairs = issue.issue_pairs(st, mode, timing, start, end)
    quantiles = [float(q) for q in cfg["quantiles"]]
    wx = cfg.get("weather_features", True)   # bool, list, or a mapping by mode and/or target
    wx = wx.get(mode, wx) if isinstance(wx, dict) else wx
    wx = wx.get(target, False) if isinstance(wx, dict) else wx
    X = issue.build(st, pairs, target, mode, timing, weather=wx,
                    quantiles=quantiles)
    cal_cfg = cfg.get("calibration") or {}
    if mode == "intraday":
        X["lead_band"] = lead_band(X["lead_slots"], cal_cfg.get("lead_band_slots", [4, 8, 16]))
    bad = X["outage"].astype(bool)
    if target == "solar":
        bad |= X["curtailment"].astype(bool) | X["data_gap"].astype(bool)
    usable = X["y"].notna() & ~bad
    calib_days = int({**c1["split"], **cfg.get("data", {})}.get("calib_days", 60))
    q_lo, q_hi = min(quantiles), max(quantiles)
    groups = list((cal_cfg.get("groups") or {}).get(mode, []))
    split = (cal_cfg.get("split_by") or {}).get(target)
    lower = 0.0 if target == "solar" else None

    history = issue.History(st, target, timing)
    seconds: dict[str, float] = defaultdict(float)
    out, cal_out, report = [], [], []
    for m0, m1 in months(test_from, end):
        test = X[(X["ts"] >= m0) & (X["ts"] < m1)].copy()
        if test.empty:
            continue
        # observed by the month's first issue: slot ts is known once ts + 15 min <= issue time
        cut = test["issue_time"].min() - issue.SLOT
        train = X[(X["ts"] <= cut) & usable]
        cal = pd.DataFrame()
        if cal_cfg:
            cal = X[(X["ts"] > cut - pd.Timedelta(days=calib_days)) & (X["ts"] <= cut)]
            cal = metrics.scored_rows(cal).copy()
            if cal.empty:
                raise ValueError(f"no calibration rows before {m0}; move the window later")
            cal_cut = cal["issue_time"].min() - issue.SLOT
            cal_train = X[(X["ts"] <= cal_cut) & usable]
        for name in forecasters_for(cfg, target, mode):
            t0 = time.perf_counter()
            fname, q = _predict(name, train, test, quantiles, history)
            seconds[fname] += time.perf_counter() - t0
            _put(test, fname, q, quantiles)
            if not cal_cfg:
                continue
            t0 = time.perf_counter()
            _, qc = _predict(name, cal_train, cal, quantiles, history)
            seconds[fname] += time.perf_counter() - t0
            _put(cal, fname, qc, quantiles)
            lo_c, hi_c = f"{fname}__{qcol(q_lo)}", f"{fname}__{qcol(q_hi)}"
            adj = calibrate.fit(cal, lo_c, hi_c, q_lo, q_hi,
                                [*([split] if split else []), *groups],
                                int(cal_cfg.get("min_n", 30)))
            lo, hi = calibrate.apply(test, lo_c, fname, hi_c, adj, lower)
            cname = fname + CAL_SUFFIX
            test[cname] = test[fname]
            test[f"{cname}__{qcol(q_lo)}"], test[f"{cname}__{qcol(q_hi)}"] = lo, hi
            clo, chi = calibrate.apply(cal, lo_c, fname, hi_c, adj, lower)
            report.append({"month": m0.tz_convert("Asia/Colombo").strftime("%Y-%m"),
                           "model": fname, "n_calib": int(cal[lo_c].notna().sum()),
                           "cover80_calib_raw": calibrate.coverage(cal["y"], cal[lo_c],
                                                                   cal[hi_c]),
                           "cover80_calib_cal": calibrate.coverage(cal["y"], clo, chi),
                           "adj_lo_all": adj.adj_lo_all, "adj_hi_all": adj.adj_hi_all})
        out.append(test)
        if cal_cfg:
            cal_out.append(cal.assign(month=m0))
    res = pd.concat(out, ignore_index=True)
    res["season"] = res["season"].astype(str)
    calib = pd.concat(cal_out, ignore_index=True) if cal_out else pd.DataFrame()
    if cal_cfg.get("update", "monthly") == "daily":
        names = [label(n) for n in forecasters_for(cfg, target, mode)]
        window = pd.Timedelta(days=int(cal_cfg.get("window_days", calib_days)))
        report = _rolling_calibrate(res, cal_out[0], names, window, q_lo, q_hi, groups,
                                    int(cal_cfg.get("min_n", 30)), lower,
                                    float(cal_cfg.get("aci_gamma", 0.0)), split)
    if target == "solar":
        # models worked with the capacity known at issue; score on the true capacity (scope.md §1)
        for df, names in ((res, model_names(cfg, target, mode)),
                          (calib, model_names(cfg, target, mode))):
            _to_true_capacity(df, names)
    return Result(res, calib, pd.DataFrame(report), dict(seconds))


def _to_true_capacity(df: pd.DataFrame, names: list[str]) -> None:
    """Re-express y and all forecasts as % of the capacity seen afterwards (MW are unchanged)."""
    if df.empty:
        return
    f = df["capacity_known_mw"] / df["capacity_mw"]
    for c in ["y", *[c for n in names for c in metrics.quantile_cols(df, n).values() if c in df]]:
        df[c] = df[c] * f


def _rolling_calibrate(res: pd.DataFrame, first_cal: pd.DataFrame, names: list[str],
                       window: pd.Timedelta, q_lo: float, q_hi: float, groups: list[str],
                       min_n: int, lower: float | None, gamma: float = 0.0,
                       split: str | None = None,
                       ) -> list[dict[str, Any]]:
    """Recalibrate every issue day on the `window` of out-of-sample errors known by then.

    The error archive is the first month's calibration window plus the test predictions
    themselves (each made by a model fitted before its month, so all out-of-sample). An error
    joins the archive once its slot has been observed (ts <= issue time - 15 min). This follows
    seasonal change faster than a fixed window before each month. Overwrites the `+cal` columns.

    gamma > 0 adds adaptive conformal inference (Gibbs & Candes 2021), per tail: each issue day
    the tail level moves by gamma x (target miss rate - miss rate of the calibrated range on the
    slots observed since the last issue day). Too many misses -> wider; too few -> narrower.
    This keeps the long-run coverage on target even when the error level drifts. Misses on
    curtailment days never move the level (scope.md §8): they reflect an order, not the forecast.

    `split` (e.g. "day_group") calibrates each value of that column on its own: own errors, own
    tail levels.
    """
    archive = pd.concat([first_cal, metrics.scored_rows(res)], ignore_index=True)
    archive = archive.sort_values("ts").drop_duplicates(["issue_time", "ts"], keep="last")
    ats = pd.DatetimeIndex(archive["ts"])
    day = res["issue_time"].dt.tz_convert("Asia/Colombo").dt.date
    report = []
    learn = res.index.isin(metrics.scored_rows(res).index) & ~res["curtailment"].astype(bool)
    parts = sorted(res[split].unique()) if split else [None]
    state = {(f, g): [q_lo, 1 - q_hi] for f in names for g in parts}  # tail levels (lo, hi)
    pending: dict[tuple[str, Any], list[pd.DataFrame]] = {k: [] for k in state}
    for d, idx in sorted(res.groupby(day).groups.items()):
        cut = res.loc[idx, "issue_time"].min() - issue.SLOT
        seen_all = archive.iloc[ats.searchsorted(cut - window, side="right"):
                                ats.searchsorted(cut, side="right")]
        for part in parts:
            p_idx = idx if part is None else idx[(res.loc[idx, split] == part).to_numpy()]
            a = seen_all if part is None else seen_all[seen_all[split] == part]
            if len(p_idx) == 0:
                continue
            rows = res.loc[p_idx]
            for fname in names:
                lo_c, hi_c = f"{fname}__{qcol(q_lo)}", f"{fname}__{qcol(q_hi)}"
                if lo_c not in res:
                    continue
                key = (fname, part)
                if gamma > 0 and pending[key]:
                    pend = pd.concat(pending[key])
                    seen = pend["ts"] <= cut
                    if seen.any():
                        miss = pend.loc[seen, ["miss_lo", "miss_hi"]].mean().to_numpy()
                        want = np.array([q_lo, 1 - q_hi])
                        new = np.clip(np.array(state[key]) + gamma * (want - miss), 0.005, 0.5)
                        state[key] = [float(new[0]), float(new[1])]
                    pending[key] = [pend[~seen]]
                t_lo, t_hi = state[key]
                adj = calibrate.fit(a, lo_c, hi_c, t_lo, 1 - t_hi, groups, min_n)
                lo, hi = calibrate.apply(rows, lo_c, fname, hi_c, adj, lower)
                cname = fname + CAL_SUFFIX
                res.loc[p_idx, f"{cname}__{qcol(q_lo)}"] = lo.to_numpy()
                res.loc[p_idx, f"{cname}__{qcol(q_hi)}"] = hi.to_numpy()
                if gamma > 0:
                    ok = learn.loc[p_idx].to_numpy() & rows["y"].notna().to_numpy()
                    pending[key].append(pd.DataFrame({
                        "ts": rows["ts"].to_numpy()[ok],
                        "miss_lo": (rows["y"].to_numpy() < lo.to_numpy())[ok],
                        "miss_hi": (rows["y"].to_numpy() > hi.to_numpy())[ok]}))
                # the acceptance check uses the nominal levels (with ACI the used levels move)
                nom = adj if gamma <= 0 else calibrate.fit(a, lo_c, hi_c, q_lo, q_hi, groups,
                                                           min_n)
                clo, chi = calibrate.apply(a, lo_c, fname, hi_c, nom, lower)
                report.append({"month": pd.Timestamp(d).strftime("%Y-%m"), "day": str(d),
                               "part": part or "all",
                               "model": fname, "n_calib": int(a[lo_c].notna().sum()),
                               "cover80_calib_raw": calibrate.coverage(a["y"], a[lo_c], a[hi_c]),
                               "cover80_calib_cal": calibrate.coverage(a["y"], clo, chi),
                               "adj_lo_all": adj.adj_lo_all, "adj_hi_all": adj.adj_hi_all,
                               "tail_lo": t_lo, "tail_hi": t_hi})
    return report
