"""Share a required cut between plants (spec: `allocate`).

Every method takes the same `Request` and returns the cut per slot and plant (MW). `allocate` checks
the request first and the result last. If a slot needs a larger cut than the plants can give, the
plan is **best effort**: everything that can be cut is cut, `short_mw` says what is missing and the
plan is flagged insufficient. In every other slot the whole cut is covered.

Limits are a percentage of **rated** power, because that is what the inverter register (SunSpec
WMaxLimPct) and C4's export limit mean. So a plant that could make 60 MW of its rated
100 MW and must lose 25 % of its output gets a limit of 45 %, not 75 %: a 75 % limit would not cut
anything.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any

import numpy as np
import pandas as pd

SLOT_H = 0.25
TOL_MW = 1e-6


class InfeasibleError(ValueError):
    """The solver found no plan, or a plan misses a cut that was possible. Nothing is issued."""


@dataclass(frozen=True)
class Request:
    """One planning day. Rows of `avail` and entries of `required` are slots, columns are plants."""

    plant_ids: list[str]
    cap: np.ndarray        # rated MW
    price: np.ndarray      # LKR per MWh
    avail: np.ndarray      # expected output without a limit, MW
    required: np.ndarray   # MW to cut
    r_max: np.ndarray      # largest share of its output each plant may lose, 0-1
    history: np.ndarray | None = None   # LKR each plant already lost in the memory window
    scen: np.ndarray | None = None      # slots x plants x scenarios: possible outputs, MW
    # cut below the forecast at which a ceiling on the fleet's output is safe in `risk_level` of the
    # scenarios, MW per slot (`ceiling_cut`)
    required_scen: np.ndarray | None = None

    @property
    def max_cut(self) -> np.ndarray:
        """Largest cut each slot allows, MW."""
        return np.asarray((self.avail * self.r_max).sum(axis=1))


@dataclass(frozen=True)
class Allocation:
    cut: np.ndarray        # MW, after rounding the limits
    limit_pct: np.ndarray  # whole % of rated power; 100 = no limit
    loss_lkr: np.ndarray   # expected lost revenue per slot and plant
    relaxed_lkr: float = 0.0   # how far the fairness band had to be exceeded to meet the cut
    short_mw: np.ndarray = field(default_factory=lambda: np.zeros(0))   # cut that is not possible

    @property
    def insufficient(self) -> bool:
        return bool((self.short_mw > TOL_MW).any())


def waterfill(weight: np.ndarray, upper: np.ndarray, total: float) -> np.ndarray:
    """Split `total` in proportion to `weight`, no share above `upper`; the rest is re-split."""
    x = np.zeros(len(weight))
    free = (upper > 0) & (weight > 0)
    left = total
    while left > 1e-12 and free.any():
        step = left * weight * free / float(weight[free].sum())
        full = free & (x + step >= upper)
        if not full.any():
            return x + step
        left -= float((upper - x)[full].sum())
        x[full] = upper[full]
        free &= ~full
    return x


def _per_slot(weight: Callable[[Request, int], np.ndarray]) -> Callable[..., Any]:
    def method(q: Request, params: dict[str, Any]) -> tuple[np.ndarray, float]:
        ub = q.avail * q.r_max
        return np.array([waterfill(weight(q, t), ub[t], q.required[t])
                         for t in range(len(q.required))]), 0.0
    return method


def full_shutdown(q: Request, params: dict[str, Any]) -> tuple[np.ndarray, float]:
    """Today's practice: switch whole plants off, largest first, until the cut is met."""
    ub = q.avail * q.r_max
    cut = np.zeros_like(ub)
    order = np.argsort(-q.cap, kind="stable")
    for t, need in enumerate(q.required):
        done = 0.0
        for p in order:
            if done >= need - TOL_MW:
                break
            cut[t, p] = ub[t, p]
            done += ub[t, p]
    return cut, 0.0


def _band(q: Request, params: dict[str, Any]) -> tuple[np.ndarray, np.ndarray]:
    """(capacity share, allowed distance from it) per plant. Plants that cannot be limited
    (r_max = 0) have no part in the sharing, so they have share 0 and no band."""
    can = q.r_max > 0
    share = np.where(can, q.cap, 0.0) / max(float(q.cap[can].sum()), 1e-12)
    delta = float(params["delta"])
    relative = params.get("delta_mode", "absolute") == "relative"
    return share, delta * share if relative else np.where(can, delta, 0.0)


def _solve(m: Any) -> None:
    import pyomo.environ as pe

    res = pe.SolverFactory("appsi_highs").solve(m)
    if res.solver.termination_condition != pe.TerminationCondition.optimal:
        raise InfeasibleError(f"LP not solved: {res.solver.termination_condition}")


def lp_fair(q: Request, params: dict[str, Any]) -> tuple[np.ndarray, float]:
    """Least lost revenue over the day, with each plant's share of it near its capacity share.

    share_p = loss_p / total loss must be within +/- delta of cap_p / total cap. `delta_mode`:
    absolute = delta is in share points (0.05 = 5 points); relative = delta is a fraction of the
    plant's own capacity share. Meeting the cut comes first: if no split satisfies the band, the
    smallest possible excess is allowed and reported."""
    import pyomo.environ as pe

    w = np.asarray(params.get("weights", np.ones(len(q.cap))), dtype=float)
    share, band = _band(q, params)
    hist = q.history if params.get("memory") and q.history is not None else np.zeros(len(q.cap))
    hist = hist / 1000.0                       # work in thousand LKR (better scaled)
    k = q.price * SLOT_H / 1000.0
    ub = q.avail * q.r_max
    slots, plants = range(ub.shape[0]), range(ub.shape[1])

    m = pe.ConcreteModel()
    m.x = pe.Var(slots, plants, bounds=lambda _, t, p: (0.0, float(ub[t, p])))
    m.loss = pe.Var(plants, within=pe.NonNegativeReals)
    m.u = pe.Var(plants, within=pe.NonNegativeReals)
    m.total = pe.Var()
    m.def_loss = pe.Constraint(
        plants, rule=lambda m, p: m.loss[p] == sum(k[p] * m.x[t, p] for t in slots))
    m.def_total = pe.Constraint(
        expr=m.total == sum(m.loss[p] for p in plants) + float(hist.sum()))
    m.need = pe.Constraint(
        slots, rule=lambda m, t: sum(m.x[t, p] for p in plants) >= float(q.required[t]))
    m.hi = pe.Constraint(plants, rule=lambda m, p: m.loss[p] + float(hist[p])
                         - float(share[p] + band[p]) * m.total <= m.u[p])
    m.lo = pe.Constraint(plants, rule=lambda m, p: float(share[p] - band[p]) * m.total
                         - m.loss[p] - float(hist[p]) <= m.u[p])
    m.obj = pe.Objective(expr=sum(float(w[p]) * m.loss[p] for p in plants)
                         + 1000.0 * float(w.max()) * sum(m.u[p] for p in plants))
    _solve(m)
    cut = np.array([[pe.value(m.x[t, p]) for p in plants] for t in slots])
    return np.clip(cut, 0.0, ub), 1000.0 * float(sum(pe.value(m.u[p]) for p in plants))


def ceiling_cut(avail: np.ndarray, total: np.ndarray, surplus: np.ndarray,
                risk: float) -> np.ndarray:
    """Cut below the forecast that keeps the fleet safe in a share `risk` of the scenarios (MW).

    In a scenario the grid can take `total - surplus` MW of solar (rows = slots, columns =
    scenarios). A ceiling at the (1 - risk) quantile of that is low enough in `risk` of them."""
    room = np.quantile(total - surplus, 1 - risk, axis=1, method="lower")
    return np.asarray(np.maximum(avail.sum(axis=1) - room, 0.0))


def _segments(scen: np.ndarray, cap: float, k: int) -> tuple[np.ndarray, np.ndarray]:
    """Cut the range 0..rated power of one plant and slot into steps: (width MW, use 0-1).

    `use` = how much of the step is really produced on average over the scenarios. Raising a limit
    through the lowest steps lets through power that is nearly always there (use near 1); the top
    steps are only used in the sunniest scenarios. Within a step the average is exact at both ends.
    """
    edges = np.unique(np.r_[0.0, np.quantile(scen, np.linspace(0, 1, k)), cap])
    mean_out = np.minimum(scen[None, :], edges[:, None]).mean(axis=1)
    width = np.diff(edges)
    return width, np.diff(mean_out) / width


def lp_fair_scenario(q: Request, params: dict[str, Any]) -> tuple[np.ndarray, float]:
    """As `lp_fair`, but the loss is the average over the day-ahead scenario paths.

    A limit is a ceiling, so on a day with less sun than forecast it cuts less. `lp_fair` ignores
    that; here the LP chooses the ceiling L (MW) of every plant and slot and counts
    max(0, output - L) averaged over the scenarios in `q.scen`.

    - required cut: sum of (forecast - L) >= required, the rule every method obeys.
    - risk level: the sum of the ceilings is at most what the grid can take in `risk_level` of the
      scenarios (`q.required_scen`, see `ceiling_cut`). Output can never exceed its ceiling, so the
      plan is safe in at least that share of them. The first rule alone does not ensure this: a
      scenario with less sun *and* less demand than forecast needs a cut, but the limits
      hardly bite.
      `risk_ceiling: false` switches this rule off (ablation).
    - fairness: each plant's share of the *average* loss within the band of its capacity share.

    Returned cut = forecast - L. Negative = the limit is above the forecast: it only bites if the
    sun is stronger than expected, and it counts against the cut, which keeps the plan safe."""
    import pyomo.environ as pe

    if q.scen is None:
        raise ValueError("lp_fair_scenario needs scenario outputs (Request.scen)")
    share, band = _band(q, params)
    w = np.asarray(params.get("weights", np.ones(len(q.cap))), dtype=float)
    price = q.price * SLOT_H / 1000.0                     # thousand LKR per MW and slot
    on = [int(p) for p in np.flatnonzero(q.r_max > 0)]
    slots = range(len(q.required))
    need = q.required if q.required_scen is None or not params.get("risk_ceiling", True) else \
        np.minimum(np.maximum(q.required, q.required_scen), q.max_cut)
    seg = {(t, p): _segments(q.scen[t, p], float(q.cap[p]), int(params.get("segments", 20)))
           for t in slots for p in on}
    keys = [(t, p, k) for (t, p), (width, _) in seg.items() for k in range(len(width))]
    mean = q.scen.mean(axis=2)

    m = pe.ConcreteModel()
    m.y = pe.Var(keys, bounds=lambda _, t, p, k: (0.0, float(seg[t, p][0][k])))
    m.loss = pe.Var(on, within=pe.NonNegativeReals)
    m.u = pe.Var(on, within=pe.NonNegativeReals)
    m.total = pe.Var()

    def ceiling(t: int, p: int) -> Any:
        return sum(m.y[t, p, k] for k in range(len(seg[t, p][0])))

    m.def_loss = pe.Constraint(on, rule=lambda m, p: m.loss[p] == float(price[p]) * (
        float(mean[:, p].sum()) - sum(float(u) * m.y[t, p, k] for t in slots
                                      for k, u in enumerate(seg[t, p][1]))))
    m.def_total = pe.Constraint(expr=m.total == sum(m.loss[p] for p in on))
    m.need = pe.Constraint(slots, rule=lambda m, t: sum(ceiling(t, p) for p in on)
                           <= float(q.avail[t, on].sum() - need[t]) + 1e-9)
    tight = [(t, p) for t in slots for p in on if q.r_max[p] < 1]
    m.keep = pe.Constraint(tight, rule=lambda m, t, p: ceiling(t, p)
                           >= float(q.avail[t, p] * (1 - q.r_max[p])) - 1e-9)
    m.hi = pe.Constraint(on, rule=lambda m, p:
                         m.loss[p] - float(share[p] + band[p]) * m.total <= m.u[p])
    m.lo = pe.Constraint(on, rule=lambda m, p:
                         float(share[p] - band[p]) * m.total - m.loss[p] <= m.u[p])
    m.obj = pe.Objective(expr=sum(float(w[p]) * m.loss[p] for p in on)
                         + 1000.0 * float(w.max()) * sum(m.u[p] for p in on))
    _solve(m)
    cut = np.zeros_like(q.avail)
    for t, p in seg:
        cut[t, p] = q.avail[t, p] - sum(pe.value(m.y[t, p, k]) for k in range(len(seg[t, p][0])))
    return cut, 1000.0 * float(sum(pe.value(m.u[p]) for p in on))


METHODS: dict[str, Callable[[Request, dict[str, Any]], tuple[np.ndarray, float]]] = {
    "full_shutdown": full_shutdown,
    "equal_pct": _per_slot(lambda q, t: q.avail[t] * q.r_max),
    "pro_rata_capacity": _per_slot(lambda q, t: q.cap),
    # a high tariff means a smaller cut; every plant then loses the same share of its income
    "revenue_weighted": _per_slot(lambda q, t: q.avail[t] / q.price),
    "lp_fair": lp_fair,
    "lp_fair_memory": lambda q, params: lp_fair(q, {**params, "memory": True}),
    "lp_fair_scenario": lp_fair_scenario,
}


def check(q: Request) -> None:
    """Refuse bad input."""
    n = len(q.cap)
    if q.avail.shape != (len(q.required), n) or len(q.price) != n or len(q.r_max) != n:
        raise ValueError("allocation request: array sizes do not match")
    for name, a in (("capacity", q.cap), ("price", q.price), ("available output", q.avail),
                    ("required cut", q.required), ("r_max", q.r_max)):
        if not np.isfinite(a).all() or (a < 0).any():
            raise ValueError(f"allocation request: {name} has missing or negative values")
    if (q.cap <= 0).any() or (q.price <= 0).any() or (q.r_max > 1).any():
        raise ValueError("allocation request: capacity and price must be > 0, r_max at most 1")
    if (q.avail > q.cap * (1 + 1e-9)).any():
        raise ValueError("allocation request: available output above rated power")
    if q.scen is not None and (q.scen.shape[:2] != q.avail.shape or not np.isfinite(q.scen).all()
                               or (q.scen < 0).any()):
        raise ValueError("allocation request: scenario outputs do not match or are not valid")


def to_limits(q: Request, cut: np.ndarray) -> np.ndarray:
    """Whole-percent limits (devices accept integers), rounded down so the cut is never missed.

    A cut of exactly 0 means no limit; a negative one is a limit above the forecast."""
    lim = np.floor(100.0 * (q.avail - cut) / q.cap + 1e-9)
    return np.where(np.abs(cut) > TOL_MW, np.clip(lim, 0.0, 100.0), 100.0)


def output_under(limit_pct: np.ndarray, avail: np.ndarray, cap: np.ndarray) -> np.ndarray:
    """What the inverter does: the smaller of available power and the limit."""
    return np.minimum(avail, limit_pct / 100.0 * cap)


def allocate(q: Request, method: str, params: dict[str, Any] | None = None) -> Allocation:
    if method not in METHODS:
        raise ValueError(f"unknown allocation method {method!r}; have {sorted(METHODS)}")
    check(q)
    short = np.maximum(q.required - q.max_cut, 0.0)
    q = replace(q, required=q.required - short)
    raw, relaxed = METHODS[method](q, params or {})
    limit = to_limits(q, raw)
    cut = q.avail - output_under(limit, q.avail, q.cap)
    miss = float((q.required - cut.sum(axis=1)).max(initial=0.0))
    if miss > 1e-4:
        raise InfeasibleError(f"{method}: plan misses the required cut by {miss:.4f} MW")
    return Allocation(cut, limit, cut * q.price * SLOT_H, relaxed, short)


def fairness_ratio(loss: np.ndarray, cap: np.ndarray) -> np.ndarray:
    """Share of lost revenue / share of capacity. 1 = exactly its part, 2 = twice its part."""
    if loss.sum() <= 0:
        return np.ones(len(loss))
    return (loss / loss.sum()) / (cap / cap.sum())


def jain(x: np.ndarray) -> float:
    """Jain's index: 1 = all equal, 1/n = one plant carries everything."""
    return float(x.sum() ** 2 / (len(x) * (x ** 2).sum())) if (x ** 2).sum() > 0 else 1.0


def explain(q: Request, a: Allocation, plants: pd.DataFrame, starts: pd.DatetimeIndex,
            method_text: str) -> list[str]:
    """One plain-English line per plant (times in Sri Lanka time)."""
    out = []
    local = starts.tz_convert("Asia/Colombo")
    ratio = fairness_ratio(a.loss_lkr.sum(axis=0), q.cap)
    for p, r in enumerate(plants.itertuples()):
        on = np.flatnonzero(a.limit_pct[:, p] < 100)
        head = f"{r.plant_id} ({r.type}, {r.capacity_kw:,.0f} kW): "
        if len(on) == 0:
            out.append(head + "no limit on this day; other plants cover the cut.")
            continue
        lim = a.limit_pct[on, p]
        span = f"{lim.min():.0f} %" if lim.min() == lim.max() else \
            f"{lim.min():.0f}-{lim.max():.0f} %"
        end = local[on[-1]] + pd.Timedelta(minutes=15)
        kwh = 1000 * SLOT_H * a.cut[:, p].sum()
        share = 100 * a.cut[:, p].sum() / max(q.avail[:, p].sum(), 1e-9)
        out.append(
            head + f"limited to {span} of rated power in {len(on)} slots between "
            f"{local[on[0]]:%H:%M} and {end:%H:%M}. Expected loss {kwh:,.0f} kWh ({share:.0f} % of "
            f"its output in the cut period), Rs {a.loss_lkr[:, p].sum():,.0f}; its share of all "
            f"lost income is {ratio[p]:.1f} times its share of capacity. Why: {method_text}")
    return out
