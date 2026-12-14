"""
Runs one simulated day for one strategy, slot by slot, like the real system would:
the strategy decides, then the plant and battery physics decide what really happens.
"""
import numpy as np
import config as C
from data_gen import solar_forecast, curtailment_belief
from scheduler import solve

E_MIN, E_MAX = C.SOC_MIN * C.E_CAP, C.SOC_MAX * C.E_CAP


# ---------------- strategies -------------------------------------------------
class NoBattery:
    name = "0 no battery"
    uses_battery = False
    def act(self, day, t, E, budget, rng): return 0.0, 0.0


class SimpleRule:
    """Charge from solar as soon as possible, discharge at full power in the prioritised period."""
    name = "1 simple rule"
    uses_battery = True
    def act(self, day, t, E, budget, rng):
        h = t * C.DT
        if C.PRIORITY_START <= h < C.PRIORITY_END:
            return 0.0, C.P_MAX
        if 6 <= h < C.PRIORITY_START:
            return C.P_MAX, 0.0
        return 0.0, 0.0


class _Planner:
    """Base for strategies that solve the LP and follow the plan between re-plans."""
    uses_battery = True
    def __init__(self, replan_every=4):
        self.k = replan_every
        self.plan, self.plan_start = None, None
    def scenarios(self, day, t, rng):
        raise NotImplementedError
    def act(self, day, t, E, budget, rng):
        if self.plan is None or (t - self.plan_start) >= self.k:
            prices = [C.tariff(s) for s in range(t, C.SLOTS)]
            self.plan = solve(self.scenarios(day, t, rng), prices, E, budget)
            self.plan_start = t
        i = t - self.plan_start
        return self.plan["plan_c"][i], self.plan["plan_d"][i]


class PerfectForesight(_Planner):
    name = "* perfect foresight"
    def __init__(self): super().__init__(replan_every=10**6)
    def scenarios(self, day, t, rng):
        return [(1.0, day.pv[t:], day.limit[t:])]


class MPC(_Planner):
    """Re-plans with the most likely (median) forecast; assumes curtailment if q >= 0.5."""
    name = "3 MPC (median forecast)"
    def scenarios(self, day, t, rng):
        _, p50, _ = solar_forecast(day, t, rng)
        q, lim_if = curtailment_belief(day, t)
        lim = lim_if if q >= 0.5 else np.full(C.SLOTS - t, float(C.PLANT_KW))
        return [(1.0, p50, lim)]


class StochasticMPC(_Planner):
    """Plans against 6 futures: {curtailment, none} x {P10, P50, P90 solar}."""
    name = "4 uncertainty-aware MPC"
    def scenarios(self, day, t, rng):
        p10, p50, p90 = solar_forecast(day, t, rng)
        q, lim_if = curtailment_belief(day, t)
        full = np.full(C.SLOTS - t, float(C.PLANT_KW))
        out = []
        for pc, lim in ((q, lim_if), (1 - q, full)):
            if pc <= 0:
                continue
            for w, pv in ((0.3, p10), (0.4, p50), (0.3, p90)):
                out.append((pc * w, pv, lim))
        return out


# ---------------- physics -------------------------------------------------------
def run_day(day, strategy, seed=0):
    rng = np.random.default_rng(10_000 + seed)
    E = E_MIN                                  # battery emptied in last night's prioritised period
    budget = C.DAILY_EXPORT_BUDGET
    log = {k: [] for k in ("pv", "limit", "export", "spill", "charge", "discharge", "E", "price")}
    income = wear = 0.0
    for t in range(C.SLOTS):
        pv, lim, price = day.pv[t], day.limit[t], C.tariff(t)
        c, d = strategy.act(day, t, E, budget, rng) if strategy.uses_battery else (0.0, 0.0)
        # what the hardware can really do
        c = max(0.0, min(c, pv, C.P_MAX, (E_MAX - E) / (C.ETA_C * C.DT)))
        d = max(0.0, min(d, C.P_MAX, (E - E_MIN) * C.ETA_D / C.DT))
        x_cap = min(lim, max(0.0, budget) / C.DT)
        x = pv - c + d
        if x > x_cap:                          # over the limit: stop discharging first,
            cut = min(d, x - x_cap); d -= cut; x -= cut
        if x > x_cap and strategy.uses_battery:  # then absorb the excess (inverter export-limit mode)
            extra = max(0.0, min(x - x_cap, C.P_MAX - c, (E_MAX - E) / (C.ETA_C * C.DT) - c))
            c += extra; x -= extra
        spill = max(0.0, x - x_cap); x -= spill
        E += (C.ETA_C * c - d / C.ETA_D) * C.DT
        budget -= x * C.DT
        income += price * x * C.DT
        wear += C.C_DEG * (c + d) * C.DT
        for k, v in zip(log, (pv, lim, x, spill, c, d, E, price)):
            log[k].append(v)
    leftover_value = C.terminal_value() * (E - E_MIN)   # energy left is worth something tomorrow
    return {
        "income_lkr": income,
        "wear_lkr": wear,
        "net_lkr": income - wear + leftover_value,
        "spilled_kwh": sum(log["spill"]) * C.DT,
        "peak_export_kwh": sum(x for x, p in zip(log["export"], log["price"]) if p == C.PRICE_PRIORITY) * C.DT,
        "cycles": sum(log["discharge"]) * C.DT / (C.E_CAP * C.DOD),
    }, log
