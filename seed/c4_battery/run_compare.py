"""
Compare all strategies on N simulated days.

    python run_compare.py --days 30 --replan 4

Writes results.csv (one row per day and strategy) and day_plot.png
(one curtailment day: simple rule vs uncertainty-aware MPC).
"""
import argparse, time
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import config as C
from data_gen import make_day
from simulate import NoBattery, SimpleRule, PerfectForesight, MPC, StochasticMPC, run_day


def strategies(replan):
    return [NoBattery(), SimpleRule(), MPC(replan), StochasticMPC(replan), PerfectForesight()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--replan", type=int, default=4, help="re-plan every N slots (4 = hourly, 1 = every 15 min)")
    a = ap.parse_args()

    rows, logs, t0 = [], {}, time.time()
    for seed in range(a.days):
        day = make_day(seed)
        for s in strategies(a.replan):
            kpi, log = run_day(day, s, seed)
            rows.append({"day": seed, "weekend": day.weekend, "curtailed": day.curtailed,
                         "notice": day.notice, "q": round(day.q, 2), "strategy": s.name, **kpi})
            logs[(seed, s.name)] = log
        print(f"day {seed:3d}  curtailed={day.curtailed!s:5}  q={day.q:.2f}  ({time.time() - t0:.0f} s)")

    df = pd.DataFrame(rows)
    df.to_csv("results.csv", index=False)
    best = df[df.strategy == "* perfect foresight"].set_index("day").net_lkr
    df["pct_of_perfect"] = 100 * df.net_lkr / df.day.map(best)

    def summary(sub, title):
        g = sub.groupby("strategy").agg(net_lkr_per_day=("net_lkr", "mean"),
                                        pct_of_perfect=("pct_of_perfect", "mean"),
                                        spilled_kwh_per_day=("spilled_kwh", "mean"),
                                        cycles_per_day=("cycles", "mean"))
        print(f"\n== {title} ({sub.day.nunique()} days) ==")
        print(g.round(1).to_string())

    summary(df, "all days")
    summary(df[df.curtailed], "curtailment days")
    summary(df[~df.curtailed], "days without curtailment")

    # plot one curtailment day without advance notice (where planning matters most)
    pick = df[(df.curtailed) & (~df.notice)].day
    if len(pick):
        d = int(pick.iloc[0])
        h = np.arange(C.SLOTS) * C.DT
        fig, ax = plt.subplots(2, 1, figsize=(10, 7), sharex=True)
        L = logs[(d, "1 simple rule")]
        ax[0].plot(h, L["pv"], label="solar (kW)")
        ax[0].plot(h, L["limit"], "--", label="export limit (kW)")
        for name, style in (("1 simple rule", ":"), ("4 uncertainty-aware MPC", "-")):
            Ls = logs[(d, name)]
            ax[0].plot(h, Ls["export"], style, label=f"export - {name}")
            ax[1].plot(h, np.array(Ls["E"]) / C.E_CAP * 100, style, label=name)
        ax[1].axvspan(C.PRIORITY_START, C.PRIORITY_END, alpha=0.15, label="prioritised period")
        ax[0].legend(fontsize=8); ax[0].set_ylabel("kW")
        ax[1].set_ylabel("battery %"); ax[1].set_xlabel("hour"); ax[1].legend(fontsize=8)
        fig.suptitle(f"Day {d}: curtailment without notice")
        fig.tight_layout(); fig.savefig("day_plot.png", dpi=120)
        print(f"\nplot of day {d} -> day_plot.png")


if __name__ == "__main__":
    main()
