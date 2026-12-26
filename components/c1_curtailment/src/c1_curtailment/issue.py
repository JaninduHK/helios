"""Issue frames: one row per (issue_time, target slot) with only information known at issue time.

This is where leakage is prevented, so every lookup goes through a cutoff:
  * observations (target lags, clear-sky index) come from slots that END by the issue time,
    i.e. slot start <= cutoff = issue_time - 15 min;
  * a weather forecast with lead dayK for slot T is used only if T - 24h*K + publish_delay
    <= issue_time; the smallest such K is used (freshest allowed forecast);
  * the PUCSL day-ahead plan for local day D+1 is used only after its publication time on D;
  * known-in-advance features (clock, calendar, clear-sky) need no cutoff.
Unpredictable flags (`outage`, `curtailment`, `event`) are never features; they are kept for
scoring only. Past days that are unusable for the target (outage; for solar also curtailment) are
skipped by every lag except plain persistence.

Modes: `day_ahead` (issued daily at the configured local time, for all 96 slots of the next local
day) and `intraday` (issued every 15 min, for leads 1..H; lead 1 = the slot starting now).
"""

from __future__ import annotations

import warnings
from typing import Any

import numpy as np
import pandas as pd

from c1_curtailment.features import WX_VARS

DAY = pd.Timedelta(days=1)
SLOT = pd.Timedelta(minutes=15)
KNOWN_AHEAD = ["cs_ghi", "cs_ghi_norm", "sun_elev", "weekday", "weekend",
               "holiday", "poya", "adjacent", "daytype", "slot_of_day", "hour_sin", "hour_cos",
               "doy_sin", "doy_cos", "season"]
SCORING_ONLY = ["capacity_mw", "outage", "curtailment", "data_gap", "event"]
TARGET_COLS = {"solar": "solar_cf", "demand": "demand_mw"}
CSI_MIN_CS = 0.1  # clear-sky index only where clear-sky GHI > 100 W/m2


def issue_pairs(st: pd.DataFrame, mode: str, timing: dict[str, Any], start: pd.Timestamp,
                end: pd.Timestamp) -> pd.DataFrame:
    """(issue_time, ts, lead_slots) for targets with ts in [start, end)."""
    if mode == "day_ahead":
        days = pd.date_range(start.tz_convert("Asia/Colombo").normalize() - DAY,
                             end.tz_convert("Asia/Colombo").normalize(), freq="D")
        hh, mm = map(int, timing["day_ahead_issue_local"].split(":"))
        issues = (days + pd.Timedelta(hours=hh, minutes=mm)).tz_convert("UTC")
        targets = (days + DAY).tz_convert("UTC")  # next local midnight
        it = np.repeat(issues, 96)
        ts = np.repeat(targets, 96) + np.tile(np.arange(96), len(days)) * SLOT
    elif mode == "intraday":
        h = int(timing["intraday_max_lead_slots"])
        issues = pd.date_range(start - (h - 1) * SLOT, end, freq="15min")
        it = np.repeat(issues, h)
        ts = it + np.tile(np.arange(h), len(issues)) * SLOT
    else:
        raise ValueError(f"unknown mode {mode!r}")
    df = pd.DataFrame({"issue_time": pd.DatetimeIndex(it), "ts": pd.DatetimeIndex(ts)})
    df = df[(df["ts"] >= start) & (df["ts"] < end) & df["ts"].isin(st.index)]
    df["lead_slots"] = ((df["ts"] - df["issue_time"]) / SLOT).astype(int) + 1
    return df.reset_index(drop=True)


def _at(s: pd.Series, times: pd.Series | pd.DatetimeIndex) -> np.ndarray:
    return s.reindex(pd.DatetimeIndex(times)).to_numpy()


def _ceil_days(delta: pd.Series) -> np.ndarray:
    return np.ceil(delta / DAY).astype(int).to_numpy()


def unusable(st: pd.DataFrame, target: str) -> pd.Series:
    """Slots whose actual value must not be learned from or scored: outage days, and for solar
    also forced-curtailment days (recorded solar is below what the panels could produce)."""
    bad = st["outage"].astype(bool)
    if target == "solar":
        bad = bad | st["curtailment"].astype(bool)
        if "data_gap" in st:
            bad = bad | st["data_gap"].astype(bool)
    return bad


def _daily_csi(st: pd.DataFrame, bad: pd.Series) -> pd.Series:
    """Clear-sky index of each local day's daylight (sum cf / sum clear-sky); unusable days NaN."""
    day = st["date_local"]
    m = st["cs_ghi_norm"] > CSI_MIN_CS
    num = st["solar_cf"].where(m).groupby(day).sum(min_count=1)
    den = st["cs_ghi_norm"].where(m & st["solar_cf"].notna()).groupby(day).sum(min_count=1)
    out = (num / den).where(den > 1.0)
    out[bad.groupby(day).first()] = np.nan
    return out


def _calendar_week(y_ok: pd.Series, st: pd.DataFrame, T: pd.DatetimeIndex,
                   k0: np.ndarray) -> np.ndarray:
    """Calendar-aware reference: same weekday last week (back up to 4 weeks if that day was a
    holiday or unusable); a holiday counts as a Sunday and uses the latest Sunday/holiday."""
    wk = pd.Series(np.where(st["holiday"].astype(bool), 6, st["weekday"]), index=st.index)
    want = _at(wk, T)
    out = np.full(len(T), np.nan)
    sunday = want == 6
    for j in range(14):  # Sundays / holidays: latest earlier Sunday or holiday
        cand = T - pd.to_timedelta(k0 + j, unit="D")
        v = _at(y_ok, cand).astype(float)
        fill = sunday & np.isnan(out) & (_at(wk, cand) == 6) & ~np.isnan(v)
        out[fill] = v[fill]
    for w in (7, 14, 21, 28):  # other days: same weekday, 1-4 weeks back (always <= cutoff)
        cand = T - pd.Timedelta(days=w)
        v = _at(y_ok, cand).astype(float)
        fill = ~sunday & np.isnan(out) & (_at(wk, cand) == want) & ~np.isnan(v)
        out[fill] = v[fill]
    return out


def _same_daytype(y_ok: pd.Series, daytype: pd.Series, times: pd.Series,
                  k_first: np.ndarray) -> np.ndarray:
    """Value at the same slot on the latest earlier day (k >= k_first days back, up to 14) of the
    same day type as `times`, skipping outage days and gaps."""
    t = pd.DatetimeIndex(times)
    want = _at(daytype, t)
    out = np.full(len(t), np.nan)
    for j in range(14):
        cand = t - pd.to_timedelta(k_first + j, unit="D")
        v = _at(y_ok, cand).astype(float)
        fill = np.isnan(out) & (_at(daytype, cand) == want) & ~np.isnan(v)
        out[fill] = v[fill]
    return out


def _sorted_quantile(srt: np.ndarray, cnt: np.ndarray, rows: np.ndarray, q: float) -> np.ndarray:
    """Row-wise linear-interpolation quantile of NaN-padded sorted rows (= np.nanquantile)."""
    pos = q * np.maximum(cnt - 1, 0)
    lo = np.floor(pos).astype(int)
    hi = np.minimum(lo + 1, np.maximum(cnt - 1, 0))
    frac = pos - lo
    val = srt[rows, lo] * (1 - frac) + srt[rows, hi] * frac
    return np.where(cnt > 0, val, np.nan)


def _partial_day_csi(st: pd.DataFrame, bad: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Running sums (within each local day, up to and including each slot) of cf and clear-sky."""
    m = (st["cs_ghi_norm"] > CSI_MIN_CS) & st["solar_cf"].notna() & ~bad
    num = st["solar_cf"].where(m, 0.0).groupby(st["date_local"]).cumsum()
    den = st["cs_ghi_norm"].where(m, 0.0).groupby(st["date_local"]).cumsum()
    return num, den


def build(st: pd.DataFrame, pairs: pd.DataFrame, target: str, mode: str,
          timing: dict[str, Any], weather: bool | list[str] = True,
          quantiles: list[float] | None = None) -> pd.DataFrame:
    """Feature rows for (issue_time, ts) pairs; `y` is the actual value at ts (for scoring).

    Solar values are capacity factors of `capacity_known_mw` (capacity known at issue time).

    `quantiles` adds hist_q<q> columns: empirical quantiles of the same slot over the last 28
    usable days (the probabilistic baseline's input)."""
    if target == "solar" and "solar_cf_known" in st:
        # all past values are normalised by the capacity known at the time (no look-ahead)
        st = st.assign(solar_cf=st["solar_cf_known"])
    col = TARGET_COLS[target]
    y = st[col]
    X = pairs.copy()
    X["mode"] = mode
    T = pd.DatetimeIndex(X["ts"])
    cut = X["issue_time"] - SLOT
    X["target"] = target
    for c in KNOWN_AHEAD + SCORING_ONLY:
        X[c] = _at(st[c], T)
    X["capacity_known_mw"] = _at(st["capacity_known_mw"] if "capacity_known_mw" in st
                                 else st["capacity_mw"], X["issue_time"])
    X["day_group"] = np.where(X["weekend"].astype(bool) | X["holiday"].astype(bool)
                              | X["poya"].astype(bool), "rest day", "workday")
    X["hour_local"] = T.tz_convert("Asia/Colombo").hour

    # --- observation lags (all at slots <= cutoff)
    X["y_last"] = _at(y, cut)
    k0 = _ceil_days(X["ts"] - cut)
    X["y_sameslot"] = _at(y, T - pd.to_timedelta(k0, unit="D"))
    bad = unusable(st, target)
    past_ok = ~bad
    y_ok = y.where(past_ok)
    hist = np.full((len(X), 28), np.nan)
    for j in range(28):
        hist[:, j] = _at(y_ok, T - pd.to_timedelta(k0 + j, unit="D"))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # all-NaN rows -> NaN is intended
        X["y_histavg"] = np.nanmean(hist, axis=1)
    if quantiles:
        srt = np.sort(hist, axis=1)  # NaNs sort last
        cnt = np.sum(~np.isnan(hist), axis=1)
        rows = np.arange(len(hist))
        for q in quantiles:
            X[f"hist_q{q:g}"] = _sorted_quantile(srt, cnt, rows, q)
    X["y_calweek"] = _calendar_week(y_ok, st, T, k0)
    X["y_daytype"] = _same_daytype(y_ok, st["daytype"], pd.Series(T), k0)
    # the same reference at the cutoff slot: y_last - y_daytype_cut = how far off profile we are now
    X["y_daytype_cut"] = _same_daytype(y_ok, st["daytype"], cut, np.ones(len(X), dtype=int))

    if target == "solar":
        cf, cs = st["solar_cf"].where(past_ok), st["cs_ghi_norm"]
        num = sum(_at(cf.where(cs > CSI_MIN_CS), cut - i * SLOT) for i in range(4))
        den = sum(_at(cs.where((cs > CSI_MIN_CS) & cf.notna()), cut - i * SLOT) for i in range(4))
        with np.errstate(all="ignore"):
            X["csi_recent"] = np.where(np.nan_to_num(den) > 0.2, num / den, np.nan)
        # today's daylight so far (up to the cutoff) if long enough, else the latest full day
        part_num, part_den = _partial_day_csi(st, bad)
        pn, pd_ = _at(part_num, cut), _at(part_den, cut)
        with np.errstate(all="ignore"):
            today = np.where(np.nan_to_num(pd_) > 1.0, pn / pd_, np.nan)
        dcsi = _daily_csi(st, bad).ffill()
        prev = cut.dt.tz_convert("Asia/Colombo").dt.normalize().dt.tz_localize(None) - DAY
        X["csi_day"] = np.where(np.isnan(today.astype(float)),
                                dcsi.reindex(pd.DatetimeIndex(prev)).to_numpy(), today)

    # --- PUCSL day-ahead plan, once published
    hh, mm = map(int, timing["pucsl_dayahead_available_local"].split(":"))
    il = X["issue_time"].dt.tz_convert("Asia/Colombo")
    published_through = il.dt.normalize() + pd.to_timedelta(
        (il.dt.hour * 60 + il.dt.minute >= hh * 60 + mm).astype(int), unit="D")
    t_day = T.tz_convert("Asia/Colombo").normalize()
    known = (t_day <= pd.DatetimeIndex(published_through)) & _at(st["pucsl_da_complete"], T)\
        .astype(bool)
    if target == "solar":
        plan = _at(st["pucsl_da_solar_mw"], T) / X["capacity_known_mw"].to_numpy()
    else:
        plan = _at(st["pucsl_da_total_mw"], T)
    X["pucsl_plan"] = np.where(known, plan, np.nan)

    X["y"] = _at(y, T)
    if target == "solar" and "capacity_known_mw" in st:  # the target, in units known at issue
        X["y"] *= _at(st["capacity_known_mw"], T) / X["capacity_known_mw"].to_numpy()
    if not weather:
        return X

    # --- weather forecasts: freshest lead allowed by the availability rule
    delay = pd.Timedelta(hours=float(timing["weather_publish_delay_h"]))
    leads = sorted(int(c.split("_")[1][3:]) for c in {c[:7] for c in st.columns
                                                      if c.startswith("fc_day")})
    wx_cols = sorted({c.split("_", 2)[2] for c in st.columns if c.startswith("fc_day")})
    if isinstance(weather, list):  # only these variables (keeps intraday frames small)
        wx_cols = [c for c in wx_cols if c.split("__")[0] in weather]
    X["wx_lead"] = np.nan
    for c in wx_cols:
        X["wx_" + c] = np.nan
    for k in sorted(leads, reverse=True):  # fresher leads overwrite older ones
        ok = (T - k * DAY + delay) <= pd.DatetimeIndex(X["issue_time"])
        X.loc[ok, "wx_lead"] = k
        for c in wx_cols:
            X.loc[ok, "wx_" + c] = _at(st[f"fc_day{k}_{c}"], T[ok])
    ghi = [c for c in X.columns if c.startswith("wx_shortwave_radiation__")]
    X["wx_ghi_mean"] = X[ghi].mean(axis=1)
    return X


class History:
    """The past series as known at an issue time, for methods that read it directly.

    `window` is the only way in, so the same rules as in `build` hold: no observation after the
    cutoff, weather only from a lead that was already published."""

    def __init__(self, st: pd.DataFrame, target: str, timing: dict[str, Any]) -> None:
        self.cache: dict[str, dict[Any, pd.DataFrame]] = {}  # forecasts, kept by the methods
        y = st[TARGET_COLS[target]]
        self._cap = None
        if target == "solar" and "solar_cf_known" in st:
            self._cap = st["capacity_known_mw"]
            y = st["solar_cf_known"] * self._cap      # MW; divided by the capacity at issue
        self._y = y.where(~unusable(st, target)).astype(float)
        self._known = st[["cs_ghi_norm", "weekend", "holiday", "poya"]].astype(float)
        self._delay = pd.Timedelta(hours=float(timing["weather_publish_delay_h"]))
        self._wx: dict[int, pd.DataFrame] = {}
        for k in (1, 2):   # day0 is close to a measurement: past and future would not match
            cols = {v: [c for c in st.columns if c.startswith(f"fc_day{k}_{v}__")]
                    for v in WX_VARS}
            self._wx[k] = pd.DataFrame({f"wx_{v}": st[c].mean(axis=1) for v, c in cols.items()
                                        if c}, index=st.index)

    def window(self, issue_time: pd.Timestamp, end: pd.Timestamp, n: int) -> pd.DataFrame:
        """`n` past slots up to the cutoff, then every slot to `end` with `y` missing."""
        cut = issue_time - SLOT
        idx = pd.date_range(cut - (n - 1) * SLOT, end, freq=SLOT)
        out = self._known.reindex(idx)
        y = self._y.reindex(idx)
        if self._cap is not None:
            y = y / self._cap.loc[issue_time]
        out.insert(0, "y", y.where(idx <= cut))
        wx = self._wx[1].reindex(idx)
        for k, rows in ((2, idx - DAY + self._delay > issue_time),
                        (None, idx - 2 * DAY + self._delay > issue_time)):
            wx.loc[rows] = np.nan if k is None else self._wx[k].reindex(idx[rows])
        return pd.concat([out, wx], axis=1)


__all__ = ["History", "build", "issue_pairs", "TARGET_COLS", "KNOWN_AHEAD", "SCORING_ONLY",
           "WX_VARS"]
