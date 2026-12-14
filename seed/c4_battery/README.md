# Battery scheduling starter kit (Component 4)

Simulates solar days with and without curtailment and compares battery strategies:

| Strategy | File / class |
|---|---|
| 0 no battery | `simulate.NoBattery` |
| 1 simple rule (charge ASAP, discharge 17:30-21:30) | `simulate.SimpleRule` |
| 3 MPC with the median forecast | `simulate.MPC` |
| 4 uncertainty-aware (scenario) MPC | `simulate.StochasticMPC` |
| * perfect foresight (upper bound) | `simulate.PerfectForesight` |

```
python -m venv .venv
source .venv/bin/activate            (Windows: .venv\Scripts\activate)
pip install -r requirements.txt
python run_compare.py --days 60 --replan 4
```

Takes about 2 minutes for 60 days. Output: a summary table in the terminal, `results.csv`
(one row per day and strategy) and `day_plot.png` (one curtailment day, rule vs MPC).

Files:

- `config.py` - plant, battery, PUCSL tariff (Aug 2026), export cap. Values marked ILLUSTRATIVE are placeholders.
- `data_gen.py` - simulated solar, curtailment events and forecasts. Replace with NASA POWER + pvlib and Component 1 output.
- `scheduler.py` - the LP (Pyomo + HiGHS). One scenario = deterministic; several = stochastic with a shared first decision.
- `simulate.py` - strategies + slot-by-slot physics (the hardware clips what the plan asks for).
- `run_compare.py` - runs all strategies on N days and summarises.

Tested with Python 3, Pyomo 6.11, highspy (HiGHS) on Linux.
The simulator is deliberately simple: treat its numbers as a demonstration, not a research result.
