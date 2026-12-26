"""Own rooftop solar estimate for the period before PUCSL published a rooftop series.

rooftop_mw(t) = rooftop_capacity(t) * sum_p w_p * GHI_p(t) / 1000

GHI_p is the actual (ERA5) irradiance at weather point p, w_p >= 0 fitted by non-negative least
squares against the PUCSL rooftop series (`rooftop_estimate.fit` window). The sum of the weights is
the effective performance ratio; the split shows which regions the PUCSL estimate follows.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.optimize import nnls


@dataclass
class RooftopModel:
    weights: pd.Series  # per point

    def predict(self, ghi: pd.DataFrame, rooftop_cap_mw: pd.Series) -> pd.Series:
        return (ghi[self.weights.index] @ self.weights / 1000.0 * rooftop_cap_mw).rename(
            "rooftop_est_mw")


def fit(pucsl_rooftop_mw: pd.Series, ghi: pd.DataFrame, rooftop_cap_mw: pd.Series) -> RooftopModel:
    """NNLS of capacity-normalised PUCSL rooftop output on per-point GHI (kW/m2)."""
    df = pd.concat([pucsl_rooftop_mw.rename("y"), rooftop_cap_mw.rename("cap"), ghi], axis=1)
    df = df.dropna()
    a = df[ghi.columns].to_numpy() / 1000.0
    b = (df["y"] / df["cap"]).to_numpy()
    w, _ = nnls(a, b)
    return RooftopModel(pd.Series(w, index=ghi.columns, name="weight"))


def scores(est: pd.Series, ref: pd.Series, cap: pd.Series) -> dict[str, float]:
    """Daytime nMAE / nRMSE (% of rooftop capacity) and bias of the estimate vs PUCSL."""
    df = pd.concat([est.rename("e"), ref.rename("r"), cap.rename("c")], axis=1).dropna()
    df = df[(df["r"] > 0) | (df["e"] > 0)]
    err = (df["e"] - df["r"]) / df["c"]
    return {"n": len(df), "nmae_pct": float(100 * err.abs().mean()),
            "nrmse_pct": float(100 * np.sqrt((err**2).mean())),
            "bias_pct": float(100 * err.mean())}


def daily_energy(st: pd.DataFrame) -> pd.DataFrame:
    """Daily rooftop energy (MWh): PUCSL series, own estimate, flags. Local dates."""
    d = st["date_local"]
    pucsl = st["rooftop_mw"].where(st["rooftop_source"] == "pucsl")
    return pd.DataFrame({
        "pucsl_mwh": pucsl.groupby(d).sum(min_count=1) / 4,
        "estimate_mwh": st["rooftop_est_mw"].groupby(d).sum(min_count=1) / 4,
        "used_mwh": st["rooftop_mw"].groupby(d).sum(min_count=1) / 4,
        "curtailment": st["curtailment"].astype(bool).groupby(d).first(),
        "outage": st["outage"].astype(bool).groupby(d).first(),
        "event": st["event"].groupby(d).first(),
    })


def join_check(st: pd.DataFrame, switch: str, days: int = 28) -> dict[str, float]:
    """Is there a step in the rooftop series where it switches from our estimate to PUCSL?

    Compares mean daily energy of the series actually used, `days` before vs after the switch,
    with the same comparison for the estimate alone (which has no switch). If the two changes
    match, the join adds no step of its own; their difference is the step caused by the join.
    """
    e = daily_energy(st)
    e = e[~e["outage"] & ~e["curtailment"]]
    s = pd.Timestamp(switch)
    before = e[(e.index >= s - pd.Timedelta(days=days)) & (e.index < s)]
    after = e[(e.index >= s) & (e.index < s + pd.Timedelta(days=days))]
    used_change = after["used_mwh"].mean() - before["used_mwh"].mean()
    est_change = after["estimate_mwh"].mean() - before["estimate_mwh"].mean()
    ratio_after = (after["pucsl_mwh"] / after["estimate_mwh"]).mean()
    return {"used_before_mwh": float(before["used_mwh"].mean()),
            "used_after_mwh": float(after["used_mwh"].mean()),
            "estimate_change_mwh": float(est_change), "used_change_mwh": float(used_change),
            "step_from_join_mwh": float(used_change - est_change),
            "step_from_join_pct": float(100 * (used_change - est_change)
                                        / before["used_mwh"].mean()),
            "pucsl_over_estimate_after": float(ratio_after)}


def forced_cut_candidates(st: pd.DataFrame, ratio_below: float = 0.75) -> pd.DataFrame:
    """Days where PUCSL's rooftop energy is far below what the weather says panels could make.

    A weather-driven estimate cannot know about forced cuts, so a low PUCSL / estimate ratio on a
    day with real sunshine hints at a cut. Candidates only - an owner decides what is a cut.
    """
    e = daily_energy(st).dropna(subset=["pucsl_mwh", "estimate_mwh"])
    e = e[e["estimate_mwh"] > 0.5 * e["estimate_mwh"].median()]
    e["ratio"] = e["pucsl_mwh"] / e["estimate_mwh"]
    return e[e["ratio"] < ratio_below].sort_values("ratio")
