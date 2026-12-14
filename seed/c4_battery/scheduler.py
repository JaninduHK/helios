"""
The battery scheduling LP (see "The scheduling problem" in the guide).

One function covers every optimisation strategy:
  - one scenario with the true future      -> perfect foresight (upper bound)
  - one scenario with the median forecast  -> deterministic LP / MPC
  - several weighted scenarios             -> uncertainty-aware (stochastic) MPC:
    the decision for the CURRENT slot is shared by all scenarios, later slots may differ.
"""
import pyomo.environ as pe
import config as C

_solver = pe.SolverFactory("appsi_highs")


def solve(scenarios, prices, E0, budget):
    """
    scenarios: list of (probability, pv[T] kW, limit[T] kW)
    prices:    list of LKR/kWh for the T slots
    E0:        battery energy now (kWh)
    budget:    export energy still allowed in this horizon (kWh)
    returns:   dict with the decision for the current slot and the plan of the most likely scenario
    """
    T = len(prices)
    m = pe.ConcreteModel()
    m.S = pe.RangeSet(0, len(scenarios) - 1)
    m.T = pe.RangeSet(0, T - 1)
    pv = {(s, t): float(scenarios[s][1][t]) for s in m.S for t in m.T}
    lim = {(s, t): float(scenarios[s][2][t]) for s in m.S for t in m.T}

    m.c = pe.Var(m.S, m.T, bounds=lambda m, s, t: (0, min(C.P_MAX, pv[s, t])))   # charge from solar only
    m.d = pe.Var(m.S, m.T, bounds=(0, C.P_MAX))
    m.x = pe.Var(m.S, m.T, bounds=lambda m, s, t: (0, lim[s, t]))                 # export limit
    m.sp = pe.Var(m.S, m.T, bounds=(0, None))                                     # spilled (curtailed) solar
    m.E = pe.Var(m.S, m.T, bounds=(C.SOC_MIN * C.E_CAP, C.SOC_MAX * C.E_CAP))

    m.balance = pe.Constraint(m.S, m.T, rule=lambda m, s, t:
                              m.x[s, t] == pv[s, t] - m.c[s, t] - m.sp[s, t] + m.d[s, t])
    m.energy = pe.Constraint(m.S, m.T, rule=lambda m, s, t:
                             m.E[s, t] == (E0 if t == 0 else m.E[s, t - 1])
                             + (C.ETA_C * m.c[s, t] - m.d[s, t] / C.ETA_D) * C.DT)
    m.cap = pe.Constraint(m.S, rule=lambda m, s: sum(m.x[s, t] for t in m.T) * C.DT <= budget)
    # non-anticipativity: today's action cannot depend on which future happens
    m.na_c = pe.Constraint(m.S, rule=lambda m, s: m.c[s, 0] == m.c[0, 0])
    m.na_d = pe.Constraint(m.S, rule=lambda m, s: m.d[s, 0] == m.d[0, 0])

    lam = C.terminal_value()
    # tie-breaker: when two plans earn the same, prefer exporting earlier (0.1 % weight).
    # This keeps the battery empty for as long as it costs nothing, and avoids on/off discharge.
    w = [1 + 1e-3 * (1 - t / T) for t in range(T)]
    m.obj = pe.Objective(sense=pe.maximize, expr=sum(
        scenarios[s][0] * (
            sum((prices[t] * w[t] * m.x[s, t] - C.C_DEG * (m.c[s, t] + m.d[s, t])) * C.DT for t in m.T)
            + lam * m.E[s, T - 1])
        for s in m.S))

    res = _solver.solve(m)
    if res.solver.termination_condition != pe.TerminationCondition.optimal:
        raise RuntimeError(f"solver: {res.solver.termination_condition}")
    best = max(m.S, key=lambda s: scenarios[s][0])
    return {
        "charge_kw": pe.value(m.c[0, 0]),
        "discharge_kw": pe.value(m.d[0, 0]),
        "plan_E": [pe.value(m.E[best, t]) for t in m.T],
        "plan_c": [pe.value(m.c[best, t]) for t in m.T],
        "plan_d": [pe.value(m.d[best, t]) for t in m.T],
        "expected_value_lkr": pe.value(m.obj),
    }
