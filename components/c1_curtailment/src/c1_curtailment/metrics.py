"""Scores for the thesis tables (spec "Evaluation").

  nMAE, nRMSE    P50 error as % of the normaliser: installed capacity for solar (the target is
                 already a capacity factor), mean actual demand over the scored rows for demand.
  skill          1 - RMSE / RMSE(smart persistence), on rows where both have a forecast.
  pinball_pct    mean pinball (quantile) loss over the forecast's quantiles, same normaliser.
  cover80_pct    share of actuals inside the P10-P90 range (target 80 %).
  width80_pct    mean width of the P10-P90 range, same normaliser (narrower is better at equal
                 coverage).
  crps_pct       continuous ranked probability score of the split normal through P10/P50/P90
                 (see `distribution`), same normaliser; equals MAE for a point forecast.
  coverage_pct   share of scored rows for which the model produced a forecast at all
                 (e.g. the PUCSL plan only exists for some days) - not interval coverage.

Rows scored ("normal"): actual known; not an outage day; for solar also not a forced-curtailment
or rooftop data-gap day, and only with the sun up.
Forced-curtailment days are scored separately ("curtailment").
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from c1_curtailment import distribution

REFERENCE = "smart_persistence"


def _flag(df: pd.DataFrame, col: str) -> pd.Series:
    return df[col].astype(bool) if col in df else pd.Series(False, index=df.index)


def scored_rows(df: pd.DataFrame, group: str = "normal") -> pd.DataFrame:
    solar = df["target"] == "solar"
    m = df["y"].notna() & (~solar | (df["cs_ghi_norm"] > 0.05))
    curt, outage = _flag(df, "curtailment"), _flag(df, "outage")
    gap = _flag(df, "data_gap")
    m &= ~(solar & gap)  # no usable solar actual on a data-gap day
    if group == "normal":
        m &= ~outage & ~(solar & curt)
    elif group == "curtailment":
        m &= curt & (solar | ~outage)  # demand on blackout days is unusable
    else:
        raise ValueError(group)
    return df[m]


def day_kind(df: pd.DataFrame) -> pd.Series:
    k = np.where(df["poya"].astype(bool), "poya",
                 np.where(df["holiday"].astype(bool), "holiday",
                          np.where(df["weekend"].astype(bool), "weekend", "workday")))
    return pd.Series(k, index=df.index)


def quantile_cols(df: pd.DataFrame, model: str) -> dict[float, str]:
    """{quantile: column} for a model's forecast; the P50 is the bare model column."""
    out = {0.5: model}
    for c in df.columns:
        if c.startswith(f"{model}__q"):
            out[float(c.split("__q")[1])] = c
    return dict(sorted(out.items()))


def pinball(y: pd.Series, qs: dict[float, pd.Series]) -> float:
    losses = [np.maximum(q * (y - p), (q - 1) * (y - p)).mean() for q, p in qs.items()]
    return float(np.mean(losses))


def _one(g: pd.DataFrame, models: list[str], norm: float) -> pd.DataFrame:
    rows = []
    ref = g.get(REFERENCE)
    for m in models:
        e = g[m] - g["y"]
        ok = e.notna()
        row = {"model": m, "n": int(ok.sum()), "coverage_pct": 100 * ok.mean() if len(g) else 0,
               "nMAE_pct": 100 * e[ok].abs().mean() / norm,
               "nRMSE_pct": 100 * np.sqrt((e[ok] ** 2).mean()) / norm}
        if ref is not None:
            both = ok & ref.notna()
            r_ref = np.sqrt(((ref[both] - g["y"][both]) ** 2).mean())
            r_m = np.sqrt((e[both] ** 2).mean())
            row["skill"] = 1 - r_m / r_ref if r_ref > 0 else np.nan
        qc = quantile_cols(g, m)
        if len(qc) > 1 and ok.any():
            yy = g.loc[ok, "y"]
            row["pinball_pct"] = 100 * pinball(yy, {q: g.loc[ok, c] for q, c in qc.items()}) / norm
            if 0.1 in qc and 0.9 in qc:
                inside = (yy >= g.loc[ok, qc[0.1]]) & (yy <= g.loc[ok, qc[0.9]])
                row["cover80_pct"] = 100 * inside.mean()
                lo, hi = g.loc[ok, qc[0.1]], g.loc[ok, qc[0.9]]
                row["width80_pct"] = 100 * (hi - lo).mean() / norm
                lower = 0.0 if (g["target"] == "solar").all() else None
                c = distribution.crps(yy.to_numpy(), lo.to_numpy(), g.loc[ok, m].to_numpy(),
                                      hi.to_numpy(), lower)
                row["crps_pct"] = 100 * float(np.nanmean(c)) / norm
        rows.append(row)
    return pd.DataFrame(rows)


def normaliser(df: pd.DataFrame) -> float:
    """1 for solar (capacity factor); mean demand of the normal scored rows for demand."""
    s = scored_rows(df)
    return 1.0 if (df["target"] == "solar").all() else float(s["y"].mean())


def table(df: pd.DataFrame, models: list[str], by: str | None = None,
          group: str = "normal") -> pd.DataFrame:
    """Scores per model, optionally per group (column name or 'day_kind')."""
    norm = normaliser(df)
    s = scored_rows(df, group)
    if by is None:
        return _one(s, models, norm)
    key = day_kind(s) if by == "day_kind" else s[by]
    parts = [_one(g, models, norm).assign(**{by: k}) for k, g in s.groupby(key)]
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()


def gain_over(df: pd.DataFrame, models: list[str], ref: str, draws: int = 2000,
              seed: int = 42) -> pd.DataFrame:
    """CRPS of each model against `ref`, in %, with a range from resampled weeks.

    Negative = better than `ref`. Only rows where both have a forecast count. Whole weeks are
    drawn because errors of neighbouring days are alike; a range that crosses 0 means the test
    window is too short to call a winner."""
    s = scored_rows(df)
    norm = normaliser(df)
    lower = 0.0 if (s["target"] == "solar").all() else None

    def score(m: str) -> pd.Series:
        qc = quantile_cols(s, m)
        c = distribution.crps(s["y"].to_numpy(), s[qc[0.1]].to_numpy(), s[m].to_numpy(),
                              s[qc[0.9]].to_numpy(), lower)
        return pd.Series(100 * c / norm, index=s.index)

    week = s["ts"].dt.tz_convert("Asia/Colombo").dt.tz_localize(None).dt.to_period("W")
    r = score(ref)
    rng = np.random.default_rng(seed)
    rows = []
    for m in models:
        if m == ref:
            continue
        both = pd.DataFrame({"m": score(m), "r": r, "n": 1.0}).dropna()
        w = both.groupby(week).sum().to_numpy()
        if not len(w):
            continue
        d = w[rng.integers(0, len(w), (draws, len(w)))].sum(axis=1)
        lo, hi = np.percentile(100 * (d[:, 0] / d[:, 1] - 1), [5, 95])
        t = w.sum(axis=0)
        rows.append({"model": m, "n": int(t[2]), "crps_pct": t[0] / t[2],
                     f"{ref} on same rows": t[1] / t[2], "change_pct": 100 * (t[0] / t[1] - 1),
                     "p5": lo, "p95": hi})
    return pd.DataFrame(rows).sort_values("change_pct") if rows else pd.DataFrame()
