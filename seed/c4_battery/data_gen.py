"""
Simulated days: true solar output, true curtailment, and what the forecaster
(Component 1) would have said in advance. Replace with real data later:
  - solar: NASA POWER / PVGIS irradiance -> pvlib -> plant output
  - forecasts and curtailment: Component 1
"""
from dataclasses import dataclass
import numpy as np
import config as C


@dataclass
class Day:
    pv: np.ndarray            # true solar output, kW, per slot
    limit: np.ndarray         # true export limit, kW, per slot
    curtailed: bool           # did curtailment happen
    q: float                  # forecast probability of curtailment (known the evening before)
    notice: bool              # was a firm notice given the evening before
    pct: float                # true limit (share of PLANT_KW) during the event
    weekend: bool
    seed: int


def solar_profile(rng, clearness):
    h = np.arange(C.SLOTS) * C.DT + C.DT / 2
    shape = np.clip(np.sin(np.pi * (h - 6) / 12), 0, None) ** 2
    shape *= C.PEAK_YIELD_KWH_PER_KW * C.PLANT_KW / (shape.sum() * C.DT)  # clear-day energy
    # clouds: slow random wiggle (AR(1)) around the day's clearness
    noise = np.zeros(C.SLOTS)
    for t in range(1, C.SLOTS):
        noise[t] = 0.9 * noise[t - 1] + rng.normal(0, 0.06)
    pv = shape * np.clip(clearness + noise, 0.05, 1.0)
    # sometimes an afternoon storm (common in the monsoon)
    if rng.random() < 0.3:
        start = rng.integers(int(12 / C.DT), int(15 / C.DT))
        pv[start:] *= rng.uniform(0.2, 0.6)
    return np.minimum(pv, C.PLANT_KW)


def make_day(seed):
    rng = np.random.default_rng(seed)
    weekend = (seed % 7) in (5, 6)
    clearness = rng.uniform(0.55, 1.0)
    pv = solar_profile(rng, clearness)
    # forecast probability of curtailment: higher on weekends/holidays and sunny days
    q = float(rng.beta(4, 2) if weekend else rng.beta(1.5, 5)) * (0.6 + 0.4 * clearness)
    curtailed = rng.random() < q
    notice = curtailed and rng.random() < 0.5          # half of the events are announced in advance
    pct = rng.uniform(*C.CURT_LIMIT_RANGE)
    limit = np.full(C.SLOTS, float(C.PLANT_KW))
    if curtailed:
        a, b = int(C.CURT_START / C.DT), int(C.CURT_END / C.DT)
        limit[a:b] = pct * C.PLANT_KW
    return Day(pv, limit, curtailed, q, notice, pct, weekend, seed)


def solar_forecast(day, now, rng):
    """Forecast issued at slot `now` for slots now..95: (p10, p50, p90) arrays.
    Error grows with lead time; slot `now` itself is assumed measured (no error)."""
    T = C.SLOTS - now
    lead_h = np.arange(T) * C.DT
    sigma = 0.04 + 0.03 * lead_h                       # ~4 % now, ~25 % seven hours ahead
    sigma = np.minimum(sigma, 0.35)
    err = np.zeros(T)
    for t in range(1, T):
        err[t] = 0.95 * err[t - 1] + rng.normal(0, 0.05)
    p50 = day.pv[now:] * np.clip(1 + err * sigma / 0.15, 0.2, 1.8)
    p50[0] = day.pv[now]
    p10 = p50 * (1 - 1.28 * sigma)
    p90 = np.minimum(p50 * (1 + 1.28 * sigma), C.PLANT_KW)
    return np.clip(p10, 0, None), p50, p90


def curtailment_belief(day, now):
    """What the scheduler believes at slot `now`: probability that the limit applies,
    and the limit (kW per slot) if it does."""
    a = int(C.CURT_START / C.DT)
    if day.notice or now >= a:                          # announced, or the event has started (or not)
        return (1.0 if day.curtailed else 0.0), day.limit[now:].copy()
    expected = np.full(C.SLOTS, float(C.PLANT_KW))
    expected[a:int(C.CURT_END / C.DT)] = np.mean(C.CURT_LIMIT_RANGE) * C.PLANT_KW
    return day.q, expected[now:]
