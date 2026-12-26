# C1 fair allocation (M4)

### How to read this report

- **Fleet.** 40 simulated plants (53.6 MW: 72 % ground-mounted). They are invented
  and stand for the whole country: if the country must cut 20 % of its solar, so must the fleet. The
  real country is about 86 % rooftop, most of it smaller than any plant here.
- **Plan days.** Days with the level *cut likely* in the day-ahead forecast, blackout and data-gap days
  left out. On those days every daylight slot with `required_mw` > 0 gets limits.
- **Limit** = % of *rated* power, whole numbers, rounded down so the cut is never missed.
- **planned_mlkr** = lost revenue expected when the plan was made (what the LP minimises),
  million LKR. **lost_mlkr** = what was really lost, next line.
- **Lost revenue** = energy really lost x the plant's tariff, after applying the limits to the real
  weather. **Kept** = share of available solar still delivered over the plan days (all daylight).
- **Fairness ratio** = share of lost revenue / share of capacity (1 = exactly its part).
  **Jain** = Jain's index of these ratios: 1 is equal, 1/40 is one plant carrying everything.
  *Per day* = mean over plan days; *whole period* = on the summed losses.
- **jain_energy** = Jain's index on the % of its own available energy each plant lost (whole
  period). It does not depend on tariffs or on the capacity share.
- **worst_loss_pct** = % of its own energy (so also of its own income) lost by the worst-off plant;
  **worst_lkr_per_kw** = the largest loss per kW installed.
- **expected_mlkr** = average lost revenue over the 200 day-ahead scenario paths, for the limits
  as issued. This is what `lp_fair_scenario` minimises.
- **scen_covered_pct** = share of scenarios (all slots with limits) in which the limits cut enough.
  `required_mw` is the cut that covers 90 % of them, but a limit cuts less when the sun is
  weaker than forecast, so the share reached is lower. Only `lp_fair_scenario` plans for that.
- **Not covered** = daylight slots on plan days where the observed surplus was larger than the cut
  the plan delivered (safety-margin violation).
- **Insufficient** = days on which some slot needs more than all plants can give. They get a
  best-effort plan with a flag and are part of all numbers here.
- **Band relaxed** = days on which the fairness band had to be exceeded to meet the cut.

83 plan days.

## Methods compared (band 0.1, relative)

Money and safety:

| method                           |   planned_mlkr |   expected_mlkr |   lost_mlkr |   lost_income_pct |   cut_mwh |   kept_pct |   lkr_per_kwh_cut |   not_covered_pct |   scen_covered_pct |   insufficient_days |
|:---------------------------------|---------------:|----------------:|------------:|------------------:|----------:|-----------:|------------------:|------------------:|-------------------:|--------------------:|
| full_shutdown                    |         86.29  |          79.591 |      76.817 |            30.881 |   5626.78 |     67.881 |            13.652 |             2.339 |             92.865 |                   2 |
| equal_pct                        |         80.299 |          66.968 |      62.078 |            24.955 |   4351.43 |     75.161 |            14.266 |             4.459 |             86.91  |                   2 |
| pro_rata_capacity                |         80.506 |          67.21  |      62.457 |            25.108 |   4366.07 |     75.077 |            14.305 |             4.459 |             86.968 |                   2 |
| revenue_weighted                 |         77.585 |          64.533 |      59.54  |            23.935 |   4349.96 |     75.169 |            13.688 |             4.459 |             87.004 |                   2 |
| lp_fair                          |         74.951 |          68.511 |      66.306 |            26.655 |   4874.26 |     72.176 |            13.603 |             3.241 |             88.875 |                   2 |
| lp_fair_memory                   |         76.507 |          70.032 |      67.769 |            27.243 |   4998.54 |     71.467 |            13.558 |             3.241 |             89.233 |                   2 |
| lp_fair_scenario                 |         89.915 |          75.757 |      70.889 |            28.497 |   5198.53 |     70.325 |            13.636 |             3.168 |             92.168 |                   2 |
| lp_fair (absolute 0.05)          |         70.366 |          64.207 |      61.577 |            24.754 |   4828.19 |     72.439 |            12.754 |             3.314 |             88.853 |                   2 |
| lp_fair (relative 0.25)          |         73.774 |          67.404 |      65.083 |            26.163 |   4860.54 |     72.255 |            13.39  |             3.216 |             88.869 |                   2 |
| lp_fair_scenario (relative 0.25) |         88.765 |          74.791 |      69.94  |            28.116 |   5206.4  |     70.28  |            13.433 |             3.168 |             92.204 |                   2 |
| lp_fair_scenario (no 90 % rule)  |         77.202 |          64.188 |      59.286 |            23.833 |   4352.27 |     75.156 |            13.622 |             4.483 |             86.967 |                   2 |

Fairness:

| method                           |   jain_per_day |   jain_period |   ratio_min |   ratio_max |   jain_energy |   worst_loss_pct |   worst_lkr_per_kw |   band_relaxed_days |
|:---------------------------------|---------------:|--------------:|------------:|------------:|--------------:|-----------------:|-------------------:|--------------------:|
| full_shutdown                    |          0.114 |         0.17  |       0.012 |       2.671 |         0.174 |           79.232 |            3830.1  |                   0 |
| equal_pct                        |          0.903 |         0.978 |       0.665 |       1.638 |         0.998 |           26.776 |            1897.97 |                   0 |
| pro_rata_capacity                |          0.892 |         0.975 |       0.643 |       1.614 |         0.994 |           28.959 |            1881.76 |                   0 |
| revenue_weighted                 |          0.907 |         0.999 |       0.917 |       1.04  |         0.973 |           34.04  |            1155.5  |                   0 |
| lp_fair                          |          0.985 |         0.997 |       0.893 |       1.073 |         0.957 |           40.077 |            1327.74 |                   2 |
| lp_fair_memory                   |          0.833 |         0.996 |       0.899 |       1.087 |         0.95  |           42.064 |            1375.32 |                   4 |
| lp_fair_scenario                 |          0.911 |         0.997 |       0.858 |       1.102 |         0.961 |           41.447 |            1458.07 |                   2 |
| lp_fair (absolute 0.05)          |          0.225 |         0.299 |       0.018 |       2.173 |         0.277 |           62.282 |            2496.81 |                   0 |
| lp_fair (relative 0.25)          |          0.953 |         0.974 |       0.746 |       1.185 |         0.896 |           44.016 |            1439.14 |                   0 |
| lp_fair_scenario (relative 0.25) |          0.876 |         0.978 |       0.703 |       1.141 |         0.909 |           45.571 |            1489.98 |                   1 |
| lp_fair_scenario (no 90 % rule)  |          0.887 |         0.996 |       0.841 |       1.108 |         0.959 |           35.069 |            1226.48 |                   2 |

![fairness per plant](fairness_ratio.png)

## Same safety for every method

Each method's required cut is multiplied by the smallest factor (steps of 0.01) that gives at most the not-covered share of `lp_fair_scenario` (3.17 %). The factor is found on the test days themselves, so it is a fair way to compare, not a setting to use in operation.

| method            |   cut_factor |   not_covered_pct |   lost_mlkr |   cut_mwh |   jain_period |   jain_energy |   worst_loss_pct |
|:------------------|-------------:|------------------:|------------:|----------:|--------------:|--------------:|-----------------:|
| full_shutdown     |         0.8  |             3.168 |      65.392 |   4748.99 |         0.094 |         0.101 |           79.232 |
| equal_pct         |         1.21 |             3.168 |      77.397 |   5430.24 |         0.979 |         0.999 |           32.758 |
| pro_rata_capacity |         1.22 |             3.119 |      78.446 |   5490.85 |         0.977 |         0.996 |           35.386 |
| revenue_weighted  |         1.21 |             3.119 |      74.559 |   5427.36 |         1     |         0.978 |           41.121 |
| lp_fair           |         1.02 |             3.143 |      67.632 |   4971.09 |         0.997 |         0.957 |           40.835 |
| lp_fair_memory    |         1.01 |             2.973 |      72.844 |   5372.54 |         0.996 |         0.951 |           45.279 |
| lp_fair_scenario  |         1    |             3.168 |      70.889 |   5198.53 |         0.997 |         0.961 |           41.447 |

![equal safety](equal_safety.png)

**How sure is this?** Only 13 of the 83 plan days have a slot that `lp_fair_scenario` does not cover, so the factors rest on few days. The table draws whole weeks again at random (2,000 times), finds the factor again each time and gives the extra lost revenue compared with `lp_fair_scenario` (P5, middle, P95).

| method            |   extra_lost_pct_p5 |   extra_lost_pct_p50 |   extra_lost_pct_p95 |   draws_where_it_loses_more_pct |   factor_p5 |   factor_p95 |
|:------------------|--------------------:|---------------------:|---------------------:|--------------------------------:|------------:|-------------:|
| full_shutdown     |             -13.095 |               -7.131 |               -0.27  |                            4.65 |        0.72 |         0.9  |
| equal_pct         |               1.439 |                9.574 |               16.93  |                           97.25 |        1.14 |         1.3  |
| pro_rata_capacity |               2.079 |               10.245 |               16.828 |                           97.8  |        1.14 |         1.3  |
| revenue_weighted  |              -2.457 |                5.402 |               12.75  |                           86.5  |        1.14 |         1.3  |
| lp_fair           |             -12.688 |               -4.1   |                3.984 |                           21.05 |        0.94 |         1.12 |

## Fairness against lost revenue (lp_fair)

`absolute`: a plant's share of the loss may differ from its capacity share by delta share points. `relative`: by delta x its own capacity share.

| method   | band     |   delta |   lost_mlkr |   cut_mwh |   not_covered_pct |   jain_period |   jain_energy |   worst_loss_pct |   worst_lkr_per_kw |   band_relaxed_days |   insufficient_days |
|:---------|:---------|--------:|------------:|----------:|------------------:|--------------:|--------------:|-----------------:|-------------------:|--------------------:|--------------------:|
| lp_fair  | absolute |    0.01 |      65.063 |   4853.38 |             3.289 |         0.505 |         0.501 |           49.644 |            2433    |                   2 |                   2 |
| lp_fair  | absolute |    0.02 |      63.927 |   4854.28 |             3.314 |         0.478 |         0.458 |           50.079 |            2212.86 |                   0 |                   2 |
| lp_fair  | absolute |    0.05 |      61.577 |   4828.19 |             3.314 |         0.299 |         0.277 |           62.282 |            2496.81 |                   0 |                   2 |
| lp_fair  | absolute |    0.1  |      60.072 |   4819.04 |             3.314 |         0.274 |         0.247 |           71.489 |            2590.7  |                   0 |                   2 |
| lp_fair  | absolute |    0.2  |      58.843 |   4813.49 |             3.265 |         0.283 |         0.235 |           74.168 |            2424.98 |                   0 |                   2 |
| lp_fair  | relative |    0.05 |      66.745 |   4878.64 |             3.241 |         1     |         0.97  |           38.526 |            1306.84 |                   2 |                   2 |
| lp_fair  | relative |    0.1  |      66.306 |   4874.26 |             3.241 |         0.997 |         0.957 |           40.077 |            1327.74 |                   2 |                   2 |
| lp_fair  | relative |    0.25 |      65.083 |   4860.54 |             3.216 |         0.974 |         0.896 |           44.016 |            1439.14 |                   0 |                   2 |
| lp_fair  | relative |    0.5  |      63.302 |   4842.4  |             3.289 |         0.848 |         0.714 |           49.497 |            1618.37 |                   0 |                   2 |
| lp_fair  | relative |    1    |      60.659 |   4819.33 |             3.265 |         0.303 |         0.266 |           57.16  |            1868.89 |                   0 |                   2 |

The figure shows each method as planned, not at equal safety (table above). full_shutdown is left out of it (Jain far to the left; see the methods table).

![trade-off](tradeoff.png)

## Sensitivity: a rooftop-heavy fleet

- `plants`: 40 plants, 53.6 MW, 28 % rooftop
- `plants_rooftop_heavy`: 77 plants, 47.2 MW, 85 % rooftop

Money is comparable within a fleet, not between fleets (different size). The last three columns repeat the equal-safety comparison inside each fleet.

| fleet                | method           |   lost_mlkr |   cut_mwh |   not_covered_pct |   jain_period |   jain_energy |   worst_loss_pct |   worst_lkr_per_kw |   band_relaxed_days |   insufficient_days |   equal_safety_factor |   equal_safety_lost_mlkr |   equal_safety_cut_mwh |
|:---------------------|:-----------------|------------:|----------:|------------------:|--------------:|--------------:|-----------------:|-------------------:|--------------------:|--------------------:|----------------------:|-------------------------:|-----------------------:|
| plants               | full_shutdown    |      76.817 |   5626.78 |             2.339 |         0.17  |         0.174 |           79.232 |            3830.1  |                   0 |                   2 |                  0.8  |                   65.392 |                4748.99 |
| plants               | revenue_weighted |      59.54  |   4349.96 |             4.459 |         0.999 |         0.973 |           34.04  |            1155.5  |                   0 |                   2 |                  1.21 |                   74.559 |                5427.36 |
| plants               | lp_fair          |      66.306 |   4874.26 |             3.241 |         0.997 |         0.957 |           40.077 |            1327.74 |                   2 |                   2 |                  1.02 |                   67.632 |                4971.09 |
| plants               | lp_fair_scenario |      70.889 |   5198.53 |             3.168 |         0.997 |         0.961 |           41.447 |            1458.07 |                   2 |                   2 |                  1    |                   70.889 |                5198.53 |
| plants_rooftop_heavy | full_shutdown    |      68.508 |   4531.07 |             3.021 |         0.376 |         0.37  |           78.99  |            3854.82 |                   0 |                   2 |                  0.97 |                   66.516 |                4403.69 |
| plants_rooftop_heavy | revenue_weighted |      60.038 |   3845.82 |             4.362 |         1     |         0.995 |           28.012 |            1313.7  |                   0 |                   2 |                  1.2  |                   74.156 |                4749.59 |
| plants_rooftop_heavy | lp_fair          |      67.447 |   4329.04 |             3.338 |         0.992 |         0.984 |           34.242 |            1610.24 |                   0 |                   2 |                  1.05 |                   70.786 |                4543.44 |
| plants_rooftop_heavy | lp_fair_scenario |      71.581 |   4595.31 |             3.143 |         0.992 |         0.982 |           36.858 |            1728.58 |                   0 |                   2 |                  1    |                   71.581 |                4595.31 |

## Sensitivity: only part of the solar obeys limits

Same fleet, but only the largest plants, up to the share shown, take limits; the country needs the same cut. Fairness is judged among the plants that take limits. The main case is 100 %.

|   controlled, % of capacity |   plants | method           |   lost_mlkr |   cut_mwh |   not_covered_pct |   jain_period |   jain_energy |   worst_loss_pct |   worst_lkr_per_kw |   band_relaxed_days |   insufficient_days |
|----------------------------:|---------:|:-----------------|------------:|----------:|------------------:|--------------:|--------------:|-----------------:|-------------------:|--------------------:|--------------------:|
|                      55.991 |        5 | full_shutdown    |      71.961 |   5300.72 |             2.485 |         0.742 |         0.807 |           79.232 |            3830.1  |                   0 |                  27 |
|                      55.991 |        5 | revenue_weighted |      56.367 |   4363.36 |             3.899 |         0.995 |         0.985 |           51.892 |            1961.26 |                   0 |                  27 |
|                      55.991 |        5 | lp_fair          |      58.07  |   4533.47 |             3.509 |         1     |         0.969 |           57.815 |            1994.64 |                  12 |                  27 |
|                      55.991 |        5 | lp_fair_scenario |      64.704 |   5031.03 |             2.729 |         0.998 |         0.978 |           62.076 |            2225.4  |                  20 |                  27 |
|                      69.765 |        9 | full_shutdown    |      75.288 |   5527.5  |             2.339 |         0.55  |         0.583 |           79.232 |            3830.1  |                   0 |                  15 |
|                      69.765 |        9 | revenue_weighted |      58.113 |   4450.68 |             3.947 |         0.998 |         0.96  |           44.806 |            1628.8  |                   0 |                  15 |
|                      69.765 |        9 | lp_fair          |      61.195 |   4730.25 |             3.289 |         0.999 |         0.937 |           50.79  |            1672.78 |                   8 |                  15 |
|                      69.765 |        9 | lp_fair_scenario |      67.983 |   5230.52 |             2.778 |         1     |         0.95  |           54.374 |            1891.5  |                  11 |                  15 |

National numbers, all forecast days with a required cut: how often is the cut larger than the solar under control?

![solar under control](controllable_share.png)

Values: `controllable_share.csv`.

## Slots where the cut is larger than all forecast solar (national MW)

These days get a best-effort plan: every plant at 0 % in these slots, `insufficient: true`, and the missing MW in `shortfall_mw`.

| slot             |   required |   solar P50 |   solar P90 |   must-run + margin |   demand P10 |   demand P50 |   demand < must-run + margin, % of scenarios |   demand real |   observed surplus |
|:-----------------|-----------:|------------:|------------:|--------------------:|-------------:|-------------:|---------------------------------------------:|--------------:|-------------------:|
| 2026-04-19 14:00 |   1539.56  |    1524.45  |    1591.51  |                 845 |      642.16  |      1330.87 |                                         17   |          2160 |                120 |
| 2026-04-19 14:15 |   1506.08  |    1448.09  |    1522.81  |                 845 |      623.42  |      1279.65 |                                         17   |          2194 |                 81 |
| 2026-04-19 14:30 |   1423.36  |    1370.89  |    1445.6   |                 845 |      610.848 |      1291.57 |                                         18   |          2164 |                 35 |
| 2026-04-19 14:45 |   1347.83  |    1292.82  |    1362.36  |                 845 |      630.634 |      1269.5  |                                         16   |          2154 |                -35 |
| 2026-04-19 15:00 |   1203.96  |    1203.4   |    1269.38  |                 845 |      803.797 |      1315.52 |                                         14   |          2187 |               -140 |
| 2026-04-19 15:30 |   1024.78  |     999.872 |    1063.4   |                 845 |      780.48  |      1339.85 |                                         14   |          2118 |               -314 |
| 2026-04-19 15:45 |    946.76  |     896.209 |     965.827 |                 845 |      717.641 |      1337.36 |                                         15.5 |          2118 |               -399 |
| 2026-04-19 16:00 |    861.28  |     790.514 |     863.136 |                 845 |      700.973 |      1354.75 |                                         13.5 |          2130 |               -524 |
| 2026-04-19 16:15 |    699.786 |     682.739 |     752.945 |                 845 |      782.924 |      1367.28 |                                         13.5 |          2130 |               -634 |
| 2026-05-31 08:00 |    865.272 |     864.425 |     864.425 |                 963 |      821.442 |      1525.23 |                                         13.5 |          1622 |                -32 |
| 2026-05-31 16:30 |    602.354 |     598.821 |     598.821 |                 963 |      936.877 |      1702.26 |                                         10.5 |          1795 |               -335 |
| 2026-05-31 17:00 |    443.467 |     414.985 |     414.985 |                 963 |      943.853 |      1696.1  |                                         10.5 |          1842 |               -543 |
| 2026-05-31 17:15 |    351.311 |     322.034 |     322.034 |                 963 |      901.973 |      1657.89 |                                         12   |          1844 |               -629 |
| 2026-05-31 17:30 |    251.517 |     228.127 |     228.127 |                 963 |      937.317 |      1682.84 |                                         12   |          1837 |               -706 |
| 2026-05-31 17:45 |    137.656 |     133.159 |     133.159 |                 963 |      915.42  |      1676.74 |                                         12.5 |          1835 |               -790 |

**Why this happens.** `required_mw` can only exceed the forecast solar if demand falls below
must-run + margin in more than about 10 % of the scenarios (the "demand <" column). Then even zero
solar is too much.

Two things cause it on these days, and neither is a real surplus:

1. The demand forecast copies the last Sunday or holiday. The last one before 2026-04-19
   was New Year's Day (14 April) and before 2026-05-31 the unusually low 30 May.
2. The calibration had just widened the rest-day band, so demand P10 is far below P50.

Real demand stayed well above must-run + margin, and in the late afternoon there was no surplus at
all ("observed surplus" is negative). A better rest-day demand forecast (M5) is the proper fix;
hiding it by capping the cut at the forecast solar would only hide the symptom.


## Example: 2026-05-01, method lp_fair_scenario

- P0001 (ground, 5,940 kW): limited to 0-40 % of rated power in 36 slots between 07:45 and 16:45. Expected loss 13,632 kWh (52 % of its output in the cut period), Rs 197,120; its share of all lost income is 0.9 times its share of capacity. Why: lowest average loss over the day-ahead scenarios, each plant's part of it near its part of capacity.
- P0002 (ground, 1,240 kW): limited to 0-37 % of rated power in 36 slots between 07:45 and 16:45. Expected loss 2,834 kWh (56 % of its output in the cut period), Rs 40,980; its share of all lost income is 0.9 times its share of capacity. Why: lowest average loss over the day-ahead scenarios, each plant's part of it near its part of capacity.
- P0003 (ground, 6,110 kW): limited to 0-33 % of rated power in 36 slots between 07:45 and 16:45. Expected loss 22,735 kWh (82 % of its output in the cut period), Rs 227,354; its share of all lost income is 1.0 times its share of capacity. Why: lowest average loss over the day-ahead scenarios, each plant's part of it near its part of capacity.
- P0004 (ground, 8,450 kW): limited to 0-37 % of rated power in 36 slots between 07:45 and 16:45. Expected loss 22,232 kWh (58 % of its output in the cut period), Rs 321,472; its share of all lost income is 1.1 times its share of capacity. Why: lowest average loss over the day-ahead scenarios, each plant's part of it near its part of capacity.
- P0005 (ground, 2,780 kW): limited to 0-30 % of rated power in 36 slots between 07:45 and 16:45. Expected loss 10,351 kWh (82 % of its output in the cut period), Rs 103,514; its share of all lost income is 1.0 times its share of capacity. Why: lowest average loss over the day-ahead scenarios, each plant's part of it near its part of capacity.
- P0006 (ground, 6,720 kW): limited to 0-40 % of rated power in 36 slots between 07:45 and 16:45. Expected loss 18,167 kWh (60 % of its output in the cut period), Rs 262,701; its share of all lost income is 1.1 times its share of capacity. Why: lowest average loss over the day-ahead scenarios, each plant's part of it near its part of capacity.
- P0007 (ground, 2,260 kW): limited to 0-37 % of rated power in 36 slots between 07:45 and 16:45. Expected loss 6,058 kWh (65 % of its output in the cut period), Rs 87,597; its share of all lost income is 1.1 times its share of capacity. Why: lowest average loss over the day-ahead scenarios, each plant's part of it near its part of capacity.
- P0008 (ground, 1,570 kW): limited to 14-47 % of rated power in 36 slots between 07:45 and 16:45. Expected loss 2,508 kWh (36 % of its output in the cut period), Rs 57,684; its share of all lost income is 1.0 times its share of capacity. Why: lowest average loss over the day-ahead scenarios, each plant's part of it near its part of capacity.
- P0009 (ground, 1,430 kW): limited to 2-41 % of rated power in 36 slots between 07:45 and 16:45. Expected loss 3,401 kWh (53 % of its output in the cut period), Rs 49,182; its share of all lost income is 1.0 times its share of capacity. Why: lowest average loss over the day-ahead scenarios, each plant's part of it near its part of capacity.
- P0010 (ground, 2,120 kW): limited to 0-35 % of rated power in 36 slots between 07:45 and 16:45. Expected loss 7,878 kWh (82 % of its output in the cut period), Rs 78,779; its share of all lost income is 1.0 times its share of capacity. Why: lowest average loss over the day-ahead scenarios, each plant's part of it near its part of capacity.
- P0011 (rooftop, 330 kW): limited to 10-38 % of rated power in 36 slots between 07:45 and 16:45. Expected loss 644 kWh (47 % of its output in the cut period), Rs 11,253; its share of all lost income is 0.9 times its share of capacity. Why: lowest average loss over the day-ahead scenarios, each plant's part of it near its part of capacity.
- P0012 (rooftop, 460 kW): limited to 11-44 % of rated power in 36 slots between 07:45 and 16:45. Expected loss 911 kWh (44 % of its output in the cut period), Rs 15,910; its share of all lost income is 1.0 times its share of capacity. Why: lowest average loss over the day-ahead scenarios, each plant's part of it near its part of capacity.
- P0013 (rooftop, 790 kW): limited to 5-41 % of rated power in 36 slots between 07:45 and 16:45. Expected loss 1,723 kWh (48 % of its output in the cut period), Rs 26,689; its share of all lost income is 0.9 times its share of capacity. Why: lowest average loss over the day-ahead scenarios, each plant's part of it near its part of capacity.
- P0014 (rooftop, 300 kW): limited to 0-38 % of rated power in 36 slots between 07:45 and 16:45. Expected loss 644 kWh (52 % of its output in the cut period), Rs 9,988; its share of all lost income is 0.9 times its share of capacity. Why: lowest average loss over the day-ahead scenarios, each plant's part of it near its part of capacity.
- P0015 (rooftop, 630 kW): limited to 2-40 % of rated power in 36 slots between 07:45 and 16:45. Expected loss 1,370 kWh (51 % of its output in the cut period), Rs 21,220; its share of all lost income is 0.9 times its share of capacity. Why: lowest average loss over the day-ahead scenarios, each plant's part of it near its part of capacity.

All plants and days: `explanations.md`.

83 draft plans (lp_fair_scenario) written as `allocation_plan.v1` to `data/c1/runs/allocation_m3/plans.allocation_plan.v1.jsonl`.

