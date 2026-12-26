"""Reference forecasters (spec): persistence, smart persistence, PUCSL day-ahead, historical avg.

Each gives a point forecast from issue-frame columns. Ranges come from the training residuals of
that same point forecast, by local hour (P50 is the point itself). Calibration is C1-2's job.
"""

from __future__ import annotations

from typing import Any

import pandas as pd
from scipy.optimize import nnls

from c1_curtailment.models.base import qcol, register


class _Baseline:
    name = "baseline"

    def __init__(self, **params: Any) -> None:
        self.params = params
        self._resid: pd.DataFrame | None = None

    def point(self, X: pd.DataFrame) -> pd.Series:
        raise NotImplementedError

    def fit(self, train: pd.DataFrame) -> None:
        """Learn residual quantiles by local hour (used only for q != 0.5)."""
        r = (train["y"] - self.point(train)).rename("r")
        df = pd.concat([r, train["hour_local"]], axis=1).dropna()
        qs = [0.01 * i for i in range(1, 100)]
        self._resid = df.groupby("hour_local")["r"].quantile(qs).unstack() if len(df) else None

    def predict_quantiles(self, X: pd.DataFrame, quantiles: list[float]) -> pd.DataFrame:
        p = self.point(X)
        out = pd.DataFrame(index=X.index)
        for q in quantiles:
            if abs(q - 0.5) < 1e-9 or self._resid is None:
                v = p
            else:
                col = min(self._resid.columns, key=lambda c: abs(c - q))
                v = p + X["hour_local"].map(self._resid[col]).fillna(0.0)
            out[qcol(q)] = v
        solar = (X["target"] == "solar").to_numpy()
        out.loc[solar] = out.loc[solar].clip(lower=0)
        return out


@register("persistence")
class Persistence(_Baseline):
    """Intraday: the last observed slot. Day-ahead: the same slot on the latest observed day."""

    def point(self, X: pd.DataFrame) -> pd.Series:
        return X["y_last"].where(X["mode"] == "intraday", X["y_sameslot"])


@register("smart_persistence")
class SmartPersistence(_Baseline):
    """Solar: recent clear-sky index x clear-sky at the target slot (intraday: the last hour;
    day-ahead: the issue day's daylight up to the issue time, else the previous full day).
    Demand: same slot on the latest day of the same type (working day / Saturday /
    Sunday-or-holiday); intraday, shifted by the current gap to that profile (y_last minus the
    profile's value at the last observed slot)."""

    def point(self, X: pd.DataFrame) -> pd.Series:
        demand = X["y_daytype"].fillna(X["y_sameslot"])
        shift = (X["y_last"] - X["y_daytype_cut"]).fillna(0.0)
        demand = demand.where(X["mode"] != "intraday", demand + shift)
        if "csi_day" not in X:
            return demand
        csi = X["csi_day"].where(X["mode"] != "intraday", X["csi_recent"].fillna(X["csi_day"]))
        solar = (csi * X["cs_ghi_norm"]).where(X["cs_ghi_norm"] > 0, 0.0)
        return solar.where(X["target"] == "solar", demand)


@register("pucsl_dayahead")
class PucslDayAhead(_Baseline):
    """The system operator's own day-ahead dispatch plan (NaN where not published / incomplete)."""

    def point(self, X: pd.DataFrame) -> pd.Series:
        return X["pucsl_plan"]


@register("nwp_physical")
class NwpPhysical(_Baseline):
    """Solar from the weather forecast through a simple PV model, no learning of past output shape.

    Per weather point: forecast irradiance x temperature loss (-0.4 %/degC above 25 degC cell
    temperature; cell = air + 0.03 degC per W/m2). The only fitted numbers are one weight per
    point (>= 0, least squares on the training rows), which hold the overall performance ratio.
    """

    GHI, TEMP = "wx_shortwave_radiation__", "wx_temperature_2m__"

    def _pv(self, X: pd.DataFrame) -> pd.DataFrame:
        cols = [c for c in X.columns if c.startswith(self.GHI)]
        if not cols:
            raise KeyError("nwp_physical needs weather_features with shortwave_radiation and "
                           "temperature_2m")
        out = {}
        for c in cols:
            p = c[len(self.GHI):]
            cell = X[self.TEMP + p] + 0.03 * X[c]
            out[p] = X[c] / 1000 * (1 - 0.004 * (cell - 25))
        return pd.DataFrame(out, index=X.index)

    def fit(self, train: pd.DataFrame) -> None:
        d = train[train["cs_ghi_norm"] > 0.05].drop_duplicates("ts", keep="last")
        pv = self._pv(d)
        ok = pv.notna().all(axis=1) & d["y"].notna()
        w, _ = nnls(pv[ok].to_numpy(), d.loc[ok, "y"].to_numpy())
        self.weights = pd.Series(w, index=pv.columns)
        super().fit(train)

    def point(self, X: pd.DataFrame) -> pd.Series:
        p = self._pv(X)[self.weights.index] @ self.weights
        return p.where(X["cs_ghi_norm"] > 0, 0.0).clip(lower=0)


@register("hist_avg")
class HistoricalAverage(_Baseline):
    """Mean of the same slot over the last 28 observed days (outage days skipped)."""

    def point(self, X: pd.DataFrame) -> pd.Series:
        return X["y_histavg"]


@register("calendar_week")
class CalendarWeek(_Baseline):
    """Demand: same weekday last week; a holiday is treated as a Sunday (latest Sunday/holiday).
    Falls back 2-4 weeks when the reference day was a holiday or unusable. No intraday shift."""

    def point(self, X: pd.DataFrame) -> pd.Series:
        return X["y_calweek"]


@register("empirical_quantiles")
class EmpiricalQuantiles:
    """Probabilistic reference: quantiles of the same slot over the last 28 usable days.

    Nothing is fitted; the issue frame must be built with the experiment's `quantiles` so the
    hist_q<q> columns exist. P50 is the empirical median.
    """

    name = "empirical_quantiles"

    def __init__(self, **params: Any) -> None:
        self.params = params

    def fit(self, train: pd.DataFrame) -> None:
        return None

    def predict_quantiles(self, X: pd.DataFrame, quantiles: list[float]) -> pd.DataFrame:
        missing = [q for q in quantiles if f"hist_q{q:g}" not in X]
        if missing:
            raise KeyError(f"issue frame lacks hist_q columns for {missing}; build it with "
                           "quantiles=...")
        out = pd.DataFrame({qcol(q): X[f"hist_q{q:g}"] for q in quantiles}, index=X.index)
        return out.clip(lower=0)
