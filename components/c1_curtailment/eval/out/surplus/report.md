# C1 backtest `surplus`

Test window 2026-04-01 to 2026-11-25 (local), walk-forward with a monthly refit.

### How to read this report

- **Targets.** `solar` = ground + rooftop solar as a capacity factor (MW / installed solar MW).
  `demand` = **total demand**: all actual sources including rooftop (PUCSL series, our estimate
  before 2025-07-11) and BESS as given (charging lowers it). It is *not* grid demand
  (grid demand = total demand - rooftop).
- **smart_persistence** (the reference for `skill`):
  solar - the recent clear-sky index (intraday: last hour; day-ahead: today's daylight up to the
  issue time) times the clear-sky curve at the target slot;
  demand - the same slot on the latest earlier day of the same type (working day / Saturday /
  Sunday-or-holiday); intraday it is shifted by the current gap between the last reading and that
  day's value at the same time.
- **calendar_week** (demand): same weekday one week earlier; a holiday counts as a Sunday and
  uses the latest Sunday/holiday; if the reference day was a holiday, go back further weeks.
- **empirical_quantiles**: P10/P50/P90 of the same slot over the last 28 usable days.
- **pucsl_dayahead**: CEB's published plan. Its "Solar" line includes rooftop from 2025-07-06;
  before that the plan is grid-only and is not scored against our total targets.
- **n**: scored rows. **coverage_pct**: share of scored rows for which the model produced a
  forecast at all (not interval coverage). **cover80_pct**: share of actuals inside the model's
  P10-P90 range (ideal 80). **pinball_pct**: mean quantile loss over P10/P50/P90, same scale as
  nMAE (lower is better). **width80_pct**: mean P10-P90 width, same scale. **crps_pct**: CRPS of
  the split normal through P10/P50/P90 (whole-distribution error; equals MAE for a point
  forecast), same scale. Raw ranges of the point baselines are their own training residuals by
  hour.
- **`<model>+cal`**: the same forecast with its P10/P90 conformally calibrated on the 60 days
  before each test month (same P50, so same nMAE and skill; only the range changes).
- **Scored rows ("normal").** Actual known; no outage day; for solar also no forced-curtailment or
  rooftop data-gap day, and only with the sun up. Curtailment days are scored separately below:
  there the recorded solar was cut, so the error mostly shows how much was cut.
- **Test window** is April-November 2026: it contains no NE-monsoon (Dec-Feb) days.

## solar — day_ahead

| model                   |    n |   coverage_pct |   nMAE_pct |   nRMSE_pct |   skill |   pinball_pct |   cover80_pct |   width80_pct |   crps_pct |
|:------------------------|-----:|---------------:|-----------:|------------:|--------:|--------------:|--------------:|--------------:|-----------:|
| smart_persistence       | 9409 |        100     |      5.718 |       8.159 |   0     |         1.893 |        73.281 |        15.079 |      4.222 |
| smart_persistence+cal   | 9409 |        100     |      5.718 |       8.159 |   0     |         1.925 |        79.892 |        19.235 |      4.292 |
| persistence             | 9409 |        100     |      5.591 |       8.625 |  -0.057 |         1.92  |        74.864 |        14.84  |      4.249 |
| persistence+cal         | 9409 |        100     |      5.591 |       8.625 |  -0.057 |         1.978 |        80.094 |        20.024 |      4.401 |
| hist_avg                | 9409 |        100     |      5.737 |       8.365 |  -0.025 |         1.854 |        81.72  |        17.772 |      4.174 |
| hist_avg+cal            | 9409 |        100     |      5.737 |       8.365 |  -0.025 |         1.812 |        79.158 |        17.884 |      4.035 |
| empirical_quantiles     | 9409 |        100     |      5.617 |       8.519 |  -0.044 |         1.86  |        69.455 |        14.335 |      4.155 |
| empirical_quantiles+cal | 9409 |        100     |      5.617 |       8.519 |  -0.044 |         1.831 |        79.488 |        19.011 |      4.017 |
| nwp_physical            | 9409 |        100     |      5.997 |       7.888 |   0.033 |         1.85  |        66.702 |        12.819 |      4.177 |
| nwp_physical+cal        | 9409 |        100     |      5.997 |       7.888 |   0.033 |         1.666 |        81.039 |        13.141 |      3.603 |
| pucsl_dayahead          | 9320 |         99.054 |      5.846 |       7.482 |   0.084 |         1.683 |        71.18  |        12.052 |      3.811 |
| pucsl_dayahead+cal      | 9320 |         99.054 |      5.846 |       7.482 |   0.084 |         1.611 |        80.526 |        12.557 |      3.566 |

Computing time for the whole walk-forward (all monthly fits, forecasts and calibration windows), seconds:

| model               |   seconds |
|:--------------------|----------:|
| smart_persistence   |       0.2 |
| persistence         |       0.2 |
| hist_avg            |       0.2 |
| empirical_quantiles |       0   |
| nwp_physical        |       0.4 |
| pucsl_dayahead      |       0.1 |

nMAE % by season:

| season          |    n |   empirical_quantiles |   empirical_quantiles+cal |   hist_avg |   hist_avg+cal |   nwp_physical |   nwp_physical+cal |   persistence |   persistence+cal |   pucsl_dayahead |   pucsl_dayahead+cal |   smart_persistence |   smart_persistence+cal |
|:----------------|-----:|----------------------:|--------------------------:|-----------:|---------------:|---------------:|-------------------:|--------------:|------------------:|-----------------:|---------------------:|--------------------:|------------------------:|
| SW_monsoon      | 6409 |                  5.03 |                      5.03 |       5.13 |           5.13 |           5.94 |               5.94 |          5.07 |              5.07 |             6.3  |                 6.3  |                5.11 |                    5.11 |
| inter_monsoon_1 |  891 |                  6.64 |                      6.64 |       6.42 |           6.42 |           7.51 |               7.51 |          5.85 |              5.85 |             4.42 |                 4.42 |                6.31 |                    6.31 |
| inter_monsoon_2 | 2109 |                  6.98 |                      6.98 |       7.3  |           7.3  |           5.52 |               5.52 |          7.05 |              7.05 |             5.08 |                 5.08 |                7.32 |                    7.32 |

nMAE % by day_kind:

| day_kind   |    n |   empirical_quantiles |   empirical_quantiles+cal |   hist_avg |   hist_avg+cal |   nwp_physical |   nwp_physical+cal |   persistence |   persistence+cal |   pucsl_dayahead |   pucsl_dayahead+cal |   smart_persistence |   smart_persistence+cal |
|:-----------|-----:|----------------------:|--------------------------:|-----------:|---------------:|---------------:|-------------------:|--------------:|------------------:|-----------------:|---------------------:|--------------------:|------------------------:|
| holiday    |  176 |                  4.55 |                      4.55 |       4.49 |           4.49 |           5.34 |               5.34 |          5.14 |              5.14 |             3.98 |                 3.98 |                5.13 |                    5.13 |
| poya       |  262 |                  6.53 |                      6.53 |       6.06 |           6.06 |           7.05 |               7.05 |          6.74 |              6.74 |             3.44 |                 3.44 |                7.06 |                    7.06 |
| weekend    | 2389 |                  5.43 |                      5.43 |       5.34 |           5.34 |           6.48 |               6.48 |          5.51 |              5.51 |             5.31 |                 5.31 |                5.68 |                    5.68 |
| workday    | 6582 |                  5.68 |                      5.68 |       5.9  |           5.9  |           5.8  |               5.8  |          5.59 |              5.59 |             6.18 |                 6.18 |                5.69 |                    5.69 |

![solar_day_ahead](solar_day_ahead_by_hour.png)

### solar — day_ahead: forced-curtailment days (separate group)

| model                   |    n |   coverage_pct |   nMAE_pct |   nRMSE_pct |   skill |   pinball_pct |   cover80_pct |   width80_pct |   crps_pct |
|:------------------------|-----:|---------------:|-----------:|------------:|--------:|--------------:|--------------:|--------------:|-----------:|
| smart_persistence       | 1061 |            100 |      8.832 |      11.849 |   0     |         2.931 |        53.44  |        15.101 |      6.542 |
| smart_persistence+cal   | 1061 |            100 |      8.832 |      11.849 |   0     |         2.843 |        68.238 |        19.551 |      6.285 |
| persistence             | 1061 |            100 |      7.87  |      12.561 |  -0.06  |         2.855 |        63.148 |        14.681 |      6.191 |
| persistence+cal         | 1061 |            100 |      7.87  |      12.561 |  -0.06  |         2.734 |        71.725 |        18.994 |      6.039 |
| hist_avg                | 1061 |            100 |      9.802 |      13.749 |  -0.16  |         3.314 |        59.566 |        17.838 |      7.321 |
| hist_avg+cal            | 1061 |            100 |      9.802 |      13.749 |  -0.16  |         3.236 |        59.943 |        20.841 |      7.141 |
| empirical_quantiles     | 1061 |            100 |     10.612 |      14.718 |  -0.242 |         3.699 |        48.256 |        14.378 |      8.064 |
| empirical_quantiles+cal | 1061 |            100 |     10.612 |      14.718 |  -0.242 |         3.242 |        62.582 |        20.342 |      7.257 |
| nwp_physical            | 1061 |            100 |     12.002 |      15.495 |  -0.308 |         4.529 |        33.082 |        12.532 |      9.665 |
| nwp_physical+cal        | 1061 |            100 |     12.002 |      15.495 |  -0.308 |         3.808 |        48.256 |        14.121 |      8.31  |
| pucsl_dayahead          | 1061 |            100 |      6.018 |       9.34  |   0.212 |         2.04  |        72.102 |        11.939 |      4.404 |
| pucsl_dayahead+cal      | 1061 |            100 |      6.018 |       9.34  |   0.212 |         2.185 |        68.992 |        14.02  |      4.698 |

nMAE % by event:

| event               |   n |   empirical_quantiles |   empirical_quantiles+cal |   hist_avg |   hist_avg+cal |   nwp_physical |   nwp_physical+cal |   persistence |   persistence+cal |   pucsl_dayahead |   pucsl_dayahead+cal |   smart_persistence |   smart_persistence+cal |
|:--------------------|----:|----------------------:|--------------------------:|-----------:|---------------:|---------------:|-------------------:|--------------:|------------------:|-----------------:|---------------------:|--------------------:|------------------------:|
| blackout_2026_10    | 301 |                  9.37 |                      9.37 |       8.99 |           8.99 |           7.12 |               7.12 |         11.01 |             11.01 |             7.62 |                 7.62 |                8.88 |                    8.88 |
| poson_2026          |  45 |                 19.48 |                     19.48 |      18.74 |          18.74 |          25.27 |              25.27 |         19.79 |             19.79 |             3.63 |                 3.63 |               19.83 |                   19.83 |
| rooftop_off_2026_04 | 449 |                 11.86 |                     11.86 |      11.13 |          11.13 |          13.29 |              13.29 |          6.56 |              6.56 |             6.18 |                 6.18 |                9.21 |                    9.21 |
| rooftop_off_2026_08 | 176 |                 10.01 |                     10.01 |       8.24 |           8.24 |          14.35 |              14.35 |          4.48 |              4.48 |             5.32 |                 5.32 |                7.04 |                    7.04 |
| vesak_2026          |  90 |                  5.27 |                      5.27 |       4.46 |           4.46 |          10.69 |              10.69 |          4.58 |              4.58 |             2.39 |                 2.39 |                4.78 |                    4.78 |

## solar — intraday

| model                   |      n |   coverage_pct |   nMAE_pct |   nRMSE_pct |   skill |   pinball_pct |   cover80_pct |   width80_pct |   crps_pct |
|:------------------------|-------:|---------------:|-----------:|------------:|--------:|--------------:|--------------:|--------------:|-----------:|
| smart_persistence       | 150544 |        100     |      3.97  |       5.645 |   0     |         1.314 |        73.639 |        10.7   |      2.927 |
| smart_persistence+cal   | 150544 |        100     |      3.97  |       5.645 |   0     |         1.231 |        80.033 |        11.304 |      2.738 |
| persistence             | 150544 |        100     |     15.859 |      20.318 |  -2.599 |         3.742 |        81.945 |        26.789 |      8.349 |
| persistence+cal         | 150544 |        100     |     15.859 |      20.318 |  -2.599 |         3.577 |        80.623 |        22.326 |      8.273 |
| hist_avg                | 150544 |        100     |      5.749 |       8.373 |  -0.483 |         1.856 |        81.773 |        17.764 |      4.18  |
| hist_avg+cal            | 150544 |        100     |      5.749 |       8.373 |  -0.483 |         1.815 |        78.972 |        17.713 |      4.041 |
| empirical_quantiles     | 150544 |        100     |      5.629 |       8.529 |  -0.511 |         1.865 |        69.253 |        14.342 |      4.166 |
| empirical_quantiles+cal | 150544 |        100     |      5.629 |       8.529 |  -0.511 |         1.829 |        79.243 |        18.998 |      4.019 |
| nwp_physical            | 150544 |        100     |      5.353 |       7.192 |  -0.274 |         1.72  |        67.645 |        12.755 |      3.868 |
| nwp_physical+cal        | 150544 |        100     |      5.353 |       7.192 |  -0.274 |         1.544 |        80.139 |        12.517 |      3.362 |
| pucsl_dayahead          | 149120 |         99.054 |      5.846 |       7.482 |  -0.322 |         1.684 |        71.159 |        12.053 |      3.812 |
| pucsl_dayahead+cal      | 149120 |         99.054 |      5.846 |       7.482 |  -0.322 |         1.609 |        80.365 |        12.5   |      3.564 |

Computing time for the whole walk-forward (all monthly fits, forecasts and calibration windows), seconds:

| model               |   seconds |
|:--------------------|----------:|
| smart_persistence   |       3.1 |
| persistence         |       2.7 |
| hist_avg            |       2.8 |
| empirical_quantiles |       0   |
| nwp_physical        |       4.2 |
| pucsl_dayahead      |       1.1 |

nMAE % by lead time:

| lead   |    n |   empirical_quantiles |   empirical_quantiles+cal |   hist_avg |   hist_avg+cal |   nwp_physical |   nwp_physical+cal |   persistence |   persistence+cal |   pucsl_dayahead |   pucsl_dayahead+cal |   smart_persistence |   smart_persistence+cal |
|:-------|-----:|----------------------:|--------------------------:|-----------:|---------------:|---------------:|-------------------:|--------------:|------------------:|-----------------:|---------------------:|--------------------:|------------------------:|
| 15 min | 9409 |                  5.63 |                      5.63 |       5.75 |           5.75 |           5.41 |               5.41 |          2.38 |              2.38 |             5.85 |                 5.85 |                1.79 |                    1.79 |
| 30 min | 9409 |                  5.63 |                      5.63 |       5.75 |           5.75 |           5.35 |               5.35 |          4.58 |              4.58 |             5.85 |                 5.85 |                2.24 |                    2.24 |
| 45 min | 9409 |                  5.63 |                      5.63 |       5.75 |           5.75 |           5.35 |               5.35 |          6.72 |              6.72 |             5.85 |                 5.85 |                2.66 |                    2.66 |
| 1 h    | 9409 |                  5.63 |                      5.63 |       5.75 |           5.75 |           5.35 |               5.35 |          8.77 |              8.77 |             5.85 |                 5.85 |                3.03 |                    3.03 |
| 1.25 h | 9409 |                  5.63 |                      5.63 |       5.75 |           5.75 |           5.35 |               5.35 |         10.72 |             10.72 |             5.85 |                 5.85 |                3.36 |                    3.36 |
| 1.5 h  | 9409 |                  5.63 |                      5.63 |       5.75 |           5.75 |           5.35 |               5.35 |         12.59 |             12.59 |             5.85 |                 5.85 |                3.65 |                    3.65 |
| 1.75 h | 9409 |                  5.63 |                      5.63 |       5.75 |           5.75 |           5.35 |               5.35 |         14.37 |             14.37 |             5.85 |                 5.85 |                3.9  |                    3.9  |
| 2 h    | 9409 |                  5.63 |                      5.63 |       5.75 |           5.75 |           5.35 |               5.35 |         16.05 |             16.05 |             5.85 |                 5.85 |                4.12 |                    4.12 |
| 2.25 h | 9409 |                  5.63 |                      5.63 |       5.75 |           5.75 |           5.35 |               5.35 |         17.64 |             17.64 |             5.85 |                 5.85 |                4.32 |                    4.32 |
| 2.5 h  | 9409 |                  5.63 |                      5.63 |       5.75 |           5.75 |           5.35 |               5.35 |         19.13 |             19.13 |             5.85 |                 5.85 |                4.5  |                    4.5  |
| 2.75 h | 9409 |                  5.63 |                      5.63 |       5.75 |           5.75 |           5.35 |               5.35 |         20.52 |             20.52 |             5.85 |                 5.85 |                4.67 |                    4.67 |
| 3 h    | 9409 |                  5.63 |                      5.63 |       5.75 |           5.75 |           5.35 |               5.35 |         21.82 |             21.82 |             5.85 |                 5.85 |                4.82 |                    4.82 |
| 3.25 h | 9409 |                  5.63 |                      5.63 |       5.75 |           5.75 |           5.35 |               5.35 |         23.03 |             23.03 |             5.85 |                 5.85 |                4.95 |                    4.95 |
| 3.5 h  | 9409 |                  5.63 |                      5.63 |       5.75 |           5.75 |           5.35 |               5.35 |         24.14 |             24.14 |             5.85 |                 5.85 |                5.07 |                    5.07 |
| 3.75 h | 9409 |                  5.63 |                      5.63 |       5.75 |           5.75 |           5.35 |               5.35 |         25.17 |             25.17 |             5.85 |                 5.85 |                5.18 |                    5.18 |
| 4 h    | 9409 |                  5.63 |                      5.63 |       5.75 |           5.75 |           5.35 |               5.35 |         26.12 |             26.12 |             5.85 |                 5.85 |                5.28 |                    5.28 |

![solar_intraday lead](solar_intraday_by_lead.png)

nMAE % by season:

| season          |      n |   empirical_quantiles |   empirical_quantiles+cal |   hist_avg |   hist_avg+cal |   nwp_physical |   nwp_physical+cal |   persistence |   persistence+cal |   pucsl_dayahead |   pucsl_dayahead+cal |   smart_persistence |   smart_persistence+cal |
|:----------------|-------:|----------------------:|--------------------------:|-----------:|---------------:|---------------:|-------------------:|--------------:|------------------:|-----------------:|---------------------:|--------------------:|------------------------:|
| SW_monsoon      | 102544 |                  5.03 |                      5.03 |       5.13 |           5.13 |           5.16 |               5.16 |         15.37 |             15.37 |             6.3  |                 6.3  |                3.69 |                    3.69 |
| inter_monsoon_1 |  14256 |                  6.8  |                      6.8  |       6.58 |           6.58 |           6.68 |               6.68 |         17.22 |             17.22 |             4.42 |                 4.42 |                4.54 |                    4.54 |
| inter_monsoon_2 |  33744 |                  6.97 |                      6.97 |       7.29 |           7.29 |           5.37 |               5.37 |         16.76 |             16.76 |             5.08 |                 5.08 |                4.59 |                    4.59 |

nMAE % by day_kind:

| day_kind   |      n |   empirical_quantiles |   empirical_quantiles+cal |   hist_avg |   hist_avg+cal |   nwp_physical |   nwp_physical+cal |   persistence |   persistence+cal |   pucsl_dayahead |   pucsl_dayahead+cal |   smart_persistence |   smart_persistence+cal |
|:-----------|-------:|----------------------:|--------------------------:|-----------:|---------------:|---------------:|-------------------:|--------------:|------------------:|-----------------:|---------------------:|--------------------:|------------------------:|
| holiday    |   2816 |                  4.55 |                      4.55 |       4.49 |           4.49 |           4.37 |               4.37 |         16.83 |             16.83 |             3.98 |                 3.98 |                3.8  |                    3.8  |
| poya       |   4192 |                  7.07 |                      7.07 |       6.61 |           6.61 |           6.74 |               6.74 |         14.64 |             14.64 |             3.44 |                 3.44 |                4.59 |                    4.59 |
| weekend    |  38224 |                  5.43 |                      5.43 |       5.34 |           5.34 |           5.73 |               5.73 |         15.16 |             15.16 |             5.31 |                 5.31 |                3.65 |                    3.65 |
| workday    | 105312 |                  5.67 |                      5.67 |       5.9  |           5.9  |           5.19 |               5.19 |         16.14 |             16.14 |             6.18 |                 6.18 |                4.06 |                    4.06 |

![solar_intraday](solar_intraday_by_hour.png)

### solar — intraday: forced-curtailment days (separate group)

| model                   |     n |   coverage_pct |   nMAE_pct |   nRMSE_pct |   skill |   pinball_pct |   cover80_pct |   width80_pct |   crps_pct |
|:------------------------|------:|---------------:|-----------:|------------:|--------:|--------------:|--------------:|--------------:|-----------:|
| smart_persistence       | 16976 |            100 |      8.832 |      11.849 |   0     |         3.174 |        32.139 |        10.662 |      6.91  |
| smart_persistence+cal   | 16976 |            100 |      8.832 |      11.849 |   0     |         3.273 |        44.84  |        12.907 |      7.024 |
| persistence             | 16976 |            100 |     13.953 |      18.66  |  -0.575 |         3.475 |        82.74  |        26.057 |      7.481 |
| persistence+cal         | 16976 |            100 |     13.953 |      18.66  |  -0.575 |         3.298 |        88.407 |        23.357 |      7.128 |
| hist_avg                | 16976 |            100 |      9.802 |      13.749 |  -0.16  |         3.309 |        59.661 |        17.822 |      7.311 |
| hist_avg+cal            | 16976 |            100 |      9.802 |      13.749 |  -0.16  |         3.243 |        59.755 |        20.483 |      7.154 |
| empirical_quantiles     | 16976 |            100 |     10.612 |      14.718 |  -0.242 |         3.699 |        48.256 |        14.378 |      8.064 |
| empirical_quantiles+cal | 16976 |            100 |     10.612 |      14.718 |  -0.242 |         3.224 |        62.818 |        20.449 |      7.228 |
| nwp_physical            | 16976 |            100 |     10.962 |      14.341 |  -0.21  |         4.27  |        33.966 |        12.504 |      9.099 |
| nwp_physical+cal        | 16976 |            100 |     10.962 |      14.341 |  -0.21  |         3.595 |        48.498 |        13.868 |      7.854 |
| pucsl_dayahead          | 16976 |            100 |      6.018 |       9.34  |   0.212 |         2.04  |        72.196 |        11.945 |      4.404 |
| pucsl_dayahead+cal      | 16976 |            100 |      6.018 |       9.34  |   0.212 |         2.185 |        68.662 |        13.731 |      4.695 |

nMAE % by event:

| event               |    n |   empirical_quantiles |   empirical_quantiles+cal |   hist_avg |   hist_avg+cal |   nwp_physical |   nwp_physical+cal |   persistence |   persistence+cal |   pucsl_dayahead |   pucsl_dayahead+cal |   smart_persistence |   smart_persistence+cal |
|:--------------------|-----:|----------------------:|--------------------------:|-----------:|---------------:|---------------:|-------------------:|--------------:|------------------:|-----------------:|---------------------:|--------------------:|------------------------:|
| blackout_2026_10    | 4816 |                  9.37 |                      9.37 |       8.99 |           8.99 |           7.27 |               7.27 |         16.44 |             16.44 |             7.62 |                 7.62 |                8.88 |                    8.88 |
| poson_2026          |  720 |                 19.48 |                     19.48 |      18.74 |          18.74 |          22.85 |              22.85 |          5.38 |              5.38 |             3.63 |                 3.63 |               19.83 |                   19.83 |
| rooftop_off_2026_04 | 7184 |                 11.86 |                     11.86 |      11.13 |          11.13 |          11.76 |              11.76 |         14.29 |             14.29 |             6.18 |                 6.18 |                9.21 |                    9.21 |
| rooftop_off_2026_08 | 2816 |                 10.01 |                     10.01 |       8.24 |           8.24 |          13.13 |              13.13 |         10.96 |             10.96 |             5.32 |                 5.32 |                7.04 |                    7.04 |
| vesak_2026          | 1440 |                  5.27 |                      5.27 |       4.46 |           4.46 |           9.16 |               9.16 |         14.13 |             14.13 |             2.39 |                 2.39 |                4.78 |                    4.78 |

## demand — day_ahead

| model                   |     n |   coverage_pct |   nMAE_pct |   nRMSE_pct |   skill |   pinball_pct |   cover80_pct |   width80_pct |   crps_pct |
|:------------------------|------:|---------------:|-----------:|------------:|--------:|--------------:|--------------:|--------------:|-----------:|
| smart_persistence       | 22272 |        100     |      5.656 |       8.077 |   0     |         1.892 |        73.931 |        14.82  |      4.224 |
| smart_persistence+cal   | 22272 |        100     |      5.656 |       8.077 |   0     |         1.943 |        78.704 |        19.592 |      4.343 |
| calendar_week           | 22272 |        100     |      6.659 |       9.36  |  -0.159 |         2.209 |        74.214 |        17.144 |      4.939 |
| calendar_week+cal       | 22272 |        100     |      6.659 |       9.36  |  -0.159 |         2.264 |        77.878 |        22.335 |      5.046 |
| persistence             | 22272 |        100     |      7.798 |      11.095 |  -0.374 |         2.52  |        76.679 |        25.214 |      5.753 |
| persistence+cal         | 22272 |        100     |      7.798 |      11.095 |  -0.374 |         2.371 |        79.876 |        23.618 |      5.276 |
| hist_avg                | 22272 |        100     |      7.483 |      10.019 |  -0.24  |         2.33  |        77.33  |        21.918 |      5.347 |
| hist_avg+cal            | 22272 |        100     |      7.483 |      10.019 |  -0.24  |         2.193 |        77.106 |        17.756 |      4.811 |
| empirical_quantiles     | 22272 |        100     |      7.333 |      10.442 |  -0.293 |         2.34  |        72.176 |        21.172 |      5.301 |
| empirical_quantiles+cal | 22272 |        100     |      7.333 |      10.442 |  -0.293 |         2.188 |        77.173 |        19.052 |      4.768 |
| pucsl_dayahead          | 22080 |         99.138 |      5.905 |       8.047 |   0.003 |         1.798 |        73.043 |        14.688 |      4.073 |
| pucsl_dayahead+cal      | 22080 |         99.138 |      5.905 |       8.047 |   0.003 |         1.793 |        78.886 |        16.762 |      3.989 |

Computing time for the whole walk-forward (all monthly fits, forecasts and calibration windows), seconds:

| model               |   seconds |
|:--------------------|----------:|
| smart_persistence   |       0.2 |
| calendar_week       |       0.2 |
| persistence         |       0.2 |
| hist_avg            |       0.2 |
| empirical_quantiles |       0   |
| pucsl_dayahead      |       0.1 |

nMAE % by season:

| season          |     n |   calendar_week |   calendar_week+cal |   empirical_quantiles |   empirical_quantiles+cal |   hist_avg |   hist_avg+cal |   persistence |   persistence+cal |   pucsl_dayahead |   pucsl_dayahead+cal |   smart_persistence |   smart_persistence+cal |
|:----------------|------:|----------------:|--------------------:|----------------------:|--------------------------:|-----------:|---------------:|--------------:|------------------:|-----------------:|---------------------:|--------------------:|------------------------:|
| SW_monsoon      | 14688 |            5.8  |                5.8  |                  6.9  |                      6.9  |       7.17 |           7.17 |          7.83 |              7.83 |             6.05 |                 6.05 |                5.25 |                    5.25 |
| inter_monsoon_1 |  2880 |           10.74 |               10.74 |                 10.31 |                     10.31 |       9.94 |           9.94 |          7.64 |              7.64 |             5.88 |                 5.88 |                7.49 |                    7.49 |
| inter_monsoon_2 |  4704 |            6.84 |                6.84 |                  6.85 |                      6.85 |       6.96 |           6.96 |          7.79 |              7.79 |             5.47 |                 5.47 |                5.79 |                    5.79 |

nMAE % by day_kind:

| day_kind   |     n |   calendar_week |   calendar_week+cal |   empirical_quantiles |   empirical_quantiles+cal |   hist_avg |   hist_avg+cal |   persistence |   persistence+cal |   pucsl_dayahead |   pucsl_dayahead+cal |   smart_persistence |   smart_persistence+cal |
|:-----------|------:|----------------:|--------------------:|----------------------:|--------------------------:|-----------:|---------------:|--------------:|------------------:|-----------------:|---------------------:|--------------------:|------------------------:|
| holiday    |   672 |            8.42 |                8.42 |                 15.04 |                     15.04 |      13.5  |          13.5  |          8.66 |              8.66 |             6.49 |                 6.49 |                8.42 |                    8.42 |
| poya       |   864 |            9.06 |                9.06 |                 16.6  |                     16.6  |      14.97 |          14.97 |         16.33 |             16.33 |             5.92 |                 5.92 |                9.06 |                    9.06 |
| weekend    |  5856 |            6.17 |                6.17 |                  9.65 |                      9.65 |       8.01 |           8.01 |          8.21 |              8.21 |             5.33 |                 5.33 |                6.17 |                    6.17 |
| workday    | 14880 |            6.63 |                6.63 |                  5.53 |                      5.53 |       6.57 |           6.57 |          7.1  |              7.1  |             6.1  |                 6.1  |                5.13 |                    5.13 |

![demand_day_ahead](demand_day_ahead_by_hour.png)

### demand — day_ahead: forced-curtailment days (separate group)

| model                   |    n |   coverage_pct |   nMAE_pct |   nRMSE_pct |   skill |   pinball_pct |   cover80_pct |   width80_pct |   crps_pct |
|:------------------------|-----:|---------------:|-----------:|------------:|--------:|--------------:|--------------:|--------------:|-----------:|
| smart_persistence       | 1632 |            100 |     10.385 |      14.29  |   0     |         3.847 |        48.223 |        14.509 |      8.299 |
| smart_persistence+cal   | 1632 |            100 |     10.385 |      14.29  |   0     |         3.699 |        62.623 |        21.435 |      8.053 |
| calendar_week           | 1632 |            100 |     12.776 |      17.232 |  -0.206 |         4.816 |        46.63  |        16.829 |     10.345 |
| calendar_week+cal       | 1632 |            100 |     12.776 |      17.232 |  -0.206 |         4.699 |        58.456 |        22.853 |     10.151 |
| persistence             | 1632 |            100 |     10.298 |      13.528 |   0.053 |         3.316 |        64.338 |        25.083 |      7.478 |
| persistence+cal         | 1632 |            100 |     10.298 |      13.528 |   0.053 |         3.137 |        62.316 |        19.246 |      6.877 |
| hist_avg                | 1632 |            100 |     15.121 |      19.517 |  -0.366 |         5.228 |        46.262 |        21.745 |     11.406 |
| hist_avg+cal            | 1632 |            100 |     15.121 |      19.517 |  -0.366 |         5.428 |        46.814 |        20.158 |     11.488 |
| empirical_quantiles     | 1632 |            100 |     17.414 |      22.083 |  -0.545 |         5.595 |        53.248 |        23.451 |     12.157 |
| empirical_quantiles+cal | 1632 |            100 |     17.414 |      22.083 |  -0.545 |         5.593 |        50.061 |        24.877 |     11.987 |
| pucsl_dayahead          | 1632 |            100 |      6.051 |       8.535 |   0.403 |         1.959 |        69.179 |        14.108 |      4.375 |
| pucsl_dayahead+cal      | 1632 |            100 |      6.051 |       8.535 |   0.403 |         2.05  |        71.691 |        16.828 |      4.508 |

nMAE % by event:

| event               |   n |   calendar_week |   calendar_week+cal |   empirical_quantiles |   empirical_quantiles+cal |   hist_avg |   hist_avg+cal |   persistence |   persistence+cal |   pucsl_dayahead |   pucsl_dayahead+cal |   smart_persistence |   smart_persistence+cal |
|:--------------------|----:|----------------:|--------------------:|----------------------:|--------------------------:|-----------:|---------------:|--------------:|------------------:|-----------------:|---------------------:|--------------------:|------------------------:|
| poson_2026          |  96 |           19.34 |               19.34 |                 25.99 |                     25.99 |      24.68 |          24.68 |         21.32 |             21.32 |             3.78 |                 3.78 |               19.34 |                   19.34 |
| rooftop_off_2026_04 | 960 |           15.03 |               15.03 |                 19.64 |                     19.64 |      17.09 |          17.09 |          8.31 |              8.31 |             6.42 |                 6.42 |               10.84 |                   10.84 |
| rooftop_off_2026_08 | 384 |            7.3  |                7.3  |                 11.99 |                     11.99 |      10.35 |          10.35 |         10.1  |             10.1  |             6.45 |                 6.45 |                7.61 |                    7.61 |
| vesak_2026          | 192 |            9.18 |                9.18 |                 12.82 |                     12.82 |      10.03 |          10.03 |         15.12 |             15.12 |             4.53 |                 4.53 |                9.18 |                    9.18 |

## demand — intraday

| model                   |      n |   coverage_pct |   nMAE_pct |   nRMSE_pct |   skill |   pinball_pct |   cover80_pct |   width80_pct |   crps_pct |
|:------------------------|-------:|---------------:|-----------:|------------:|--------:|--------------:|--------------:|--------------:|-----------:|
| smart_persistence       | 356352 |        100     |      3.928 |       6.116 |   0     |         1.363 |        72.516 |         9.569 |      3.012 |
| smart_persistence+cal   | 356352 |        100     |      3.928 |       6.116 |   0     |         1.323 |        79.155 |        12.815 |      2.959 |
| calendar_week           | 356352 |        100     |      6.625 |       9.326 |  -0.525 |         2.197 |        74.295 |        17.082 |      4.914 |
| calendar_week+cal       | 356352 |        100     |      6.625 |       9.326 |  -0.525 |         2.233 |        77.842 |        21.545 |      4.977 |
| persistence             | 356352 |        100     |      9.805 |      12.773 |  -1.088 |         2.624 |        73.043 |        18.434 |      5.849 |
| persistence+cal         | 356352 |        100     |      9.805 |      12.773 |  -1.088 |         2.39  |        80.487 |        16.833 |      5.423 |
| hist_avg                | 356352 |        100     |      7.465 |      10.001 |  -0.635 |         2.324 |        77.236 |        21.856 |      5.333 |
| hist_avg+cal            | 356352 |        100     |      7.465 |      10.001 |  -0.635 |         2.178 |        77.086 |        17.422 |      4.769 |
| empirical_quantiles     | 356352 |        100     |      7.309 |      10.423 |  -0.704 |         2.329 |        72.346 |        21.176 |      5.281 |
| empirical_quantiles+cal | 356352 |        100     |      7.309 |      10.423 |  -0.704 |         2.16  |        77.158 |        18.764 |      4.712 |
| pucsl_dayahead          | 353280 |         99.138 |      5.905 |       8.047 |  -0.318 |         1.798 |        73.098 |        14.705 |      4.072 |
| pucsl_dayahead+cal      | 353280 |         99.138 |      5.905 |       8.047 |  -0.318 |         1.789 |        78.772 |        16.698 |      3.982 |

Computing time for the whole walk-forward (all monthly fits, forecasts and calibration windows), seconds:

| model               |   seconds |
|:--------------------|----------:|
| smart_persistence   |       3   |
| calendar_week       |       2.8 |
| persistence         |       2.9 |
| hist_avg            |       2.8 |
| empirical_quantiles |       0   |
| pucsl_dayahead      |       1.1 |

nMAE % by lead time:

| lead   |     n |   calendar_week |   calendar_week+cal |   empirical_quantiles |   empirical_quantiles+cal |   hist_avg |   hist_avg+cal |   persistence |   persistence+cal |   pucsl_dayahead |   pucsl_dayahead+cal |   smart_persistence |   smart_persistence+cal |
|:-------|------:|----------------:|--------------------:|----------------------:|--------------------------:|-----------:|---------------:|--------------:|------------------:|-----------------:|---------------------:|--------------------:|------------------------:|
| 15 min | 22272 |            6.63 |                6.63 |                  7.31 |                      7.31 |       7.46 |           7.46 |          1.92 |              1.92 |              5.9 |                  5.9 |                1.48 |                    1.48 |
| 30 min | 22272 |            6.63 |                6.63 |                  7.31 |                      7.31 |       7.46 |           7.46 |          3.47 |              3.47 |              5.9 |                  5.9 |                2.07 |                    2.07 |
| 45 min | 22272 |            6.63 |                6.63 |                  7.31 |                      7.31 |       7.46 |           7.46 |          4.91 |              4.91 |              5.9 |                  5.9 |                2.56 |                    2.56 |
| 1 h    | 22272 |            6.63 |                6.63 |                  7.31 |                      7.31 |       7.46 |           7.46 |          6.21 |              6.21 |              5.9 |                  5.9 |                2.96 |                    2.96 |
| 1.25 h | 22272 |            6.63 |                6.63 |                  7.31 |                      7.31 |       7.46 |           7.46 |          7.38 |              7.38 |              5.9 |                  5.9 |                3.3  |                    3.3  |
| 1.5 h  | 22272 |            6.63 |                6.63 |                  7.31 |                      7.31 |       7.46 |           7.46 |          8.41 |              8.41 |              5.9 |                  5.9 |                3.6  |                    3.6  |
| 1.75 h | 22272 |            6.63 |                6.63 |                  7.31 |                      7.31 |       7.46 |           7.46 |          9.31 |              9.31 |              5.9 |                  5.9 |                3.87 |                    3.87 |
| 2 h    | 22272 |            6.63 |                6.63 |                  7.31 |                      7.31 |       7.46 |           7.46 |         10.09 |             10.09 |              5.9 |                  5.9 |                4.09 |                    4.09 |
| 2.25 h | 22272 |            6.63 |                6.63 |                  7.31 |                      7.31 |       7.46 |           7.46 |         10.79 |             10.79 |              5.9 |                  5.9 |                4.29 |                    4.29 |
| 2.5 h  | 22272 |            6.63 |                6.63 |                  7.31 |                      7.31 |       7.46 |           7.46 |         11.46 |             11.46 |              5.9 |                  5.9 |                4.48 |                    4.48 |
| 2.75 h | 22272 |            6.63 |                6.63 |                  7.31 |                      7.31 |       7.46 |           7.46 |         12.12 |             12.12 |              5.9 |                  5.9 |                4.65 |                    4.65 |
| 3 h    | 22272 |            6.63 |                6.63 |                  7.31 |                      7.31 |       7.46 |           7.46 |         12.8  |             12.8  |              5.9 |                  5.9 |                4.8  |                    4.8  |
| 3.25 h | 22272 |            6.63 |                6.63 |                  7.31 |                      7.31 |       7.46 |           7.46 |         13.49 |             13.49 |              5.9 |                  5.9 |                4.95 |                    4.95 |
| 3.5 h  | 22272 |            6.63 |                6.63 |                  7.31 |                      7.31 |       7.46 |           7.46 |         14.17 |             14.17 |              5.9 |                  5.9 |                5.11 |                    5.11 |
| 3.75 h | 22272 |            6.63 |                6.63 |                  7.31 |                      7.31 |       7.46 |           7.46 |         14.84 |             14.84 |              5.9 |                  5.9 |                5.25 |                    5.25 |
| 4 h    | 22272 |            6.63 |                6.63 |                  7.31 |                      7.31 |       7.46 |           7.46 |         15.5  |             15.5  |              5.9 |                  5.9 |                5.38 |                    5.38 |

![demand_intraday lead](demand_intraday_by_lead.png)

nMAE % by season:

| season          |      n |   calendar_week |   calendar_week+cal |   empirical_quantiles |   empirical_quantiles+cal |   hist_avg |   hist_avg+cal |   persistence |   persistence+cal |   pucsl_dayahead |   pucsl_dayahead+cal |   smart_persistence |   smart_persistence+cal |
|:----------------|-------:|----------------:|--------------------:|----------------------:|--------------------------:|-----------:|---------------:|--------------:|------------------:|-----------------:|---------------------:|--------------------:|------------------------:|
| SW_monsoon      | 235008 |            5.78 |                5.78 |                  6.88 |                      6.88 |       7.16 |           7.16 |          9.49 |              9.49 |             6.05 |                 6.05 |                3.69 |                    3.69 |
| inter_monsoon_1 |  46080 |           10.59 |               10.59 |                 10.26 |                     10.26 |       9.9  |           9.9  |          9.37 |              9.37 |             5.88 |                 5.88 |                4.47 |                    4.47 |
| inter_monsoon_2 |  75264 |            6.84 |                6.84 |                  6.84 |                      6.84 |       6.94 |           6.94 |         11.05 |             11.05 |             5.47 |                 5.47 |                4.34 |                    4.34 |

nMAE % by day_kind:

| day_kind   |      n |   calendar_week |   calendar_week+cal |   empirical_quantiles |   empirical_quantiles+cal |   hist_avg |   hist_avg+cal |   persistence |   persistence+cal |   pucsl_dayahead |   pucsl_dayahead+cal |   smart_persistence |   smart_persistence+cal |
|:-----------|-------:|----------------:|--------------------:|----------------------:|--------------------------:|-----------:|---------------:|--------------:|------------------:|-----------------:|---------------------:|--------------------:|------------------------:|
| holiday    |  10752 |            8.03 |                8.03 |                 14.99 |                     14.99 |      13.45 |          13.45 |          9.09 |              9.09 |             6.49 |                 6.49 |                4.53 |                    4.53 |
| poya       |  13824 |            8.9  |                8.9  |                 16.64 |                     16.64 |      15.03 |          15.03 |          8.26 |              8.26 |             5.92 |                 5.92 |                4.69 |                    4.69 |
| weekend    |  93696 |            6.1  |                6.1  |                  9.62 |                      9.62 |       7.98 |           7.98 |          9.14 |              9.14 |             5.33 |                 5.33 |                3.94 |                    3.94 |
| workday    | 238080 |            6.63 |                6.63 |                  5.51 |                      5.51 |       6.55 |           6.55 |         10.19 |             10.19 |             6.1  |                 6.1  |                3.85 |                    3.85 |

![demand_intraday](demand_intraday_by_hour.png)

### demand — intraday: forced-curtailment days (separate group)

| model                   |     n |   coverage_pct |   nMAE_pct |   nRMSE_pct |   skill |   pinball_pct |   cover80_pct |   width80_pct |   crps_pct |
|:------------------------|------:|---------------:|-----------:|------------:|--------:|--------------:|--------------:|--------------:|-----------:|
| smart_persistence       | 26112 |            100 |      4.799 |       7.054 |   0     |         1.711 |        62.316 |         9.339 |      3.741 |
| smart_persistence+cal   | 26112 |            100 |      4.799 |       7.054 |   0     |         1.627 |        70.439 |        12.744 |      3.624 |
| calendar_week           | 26112 |            100 |     12.533 |      17.096 |  -1.423 |         4.733 |        47.733 |        16.775 |     10.162 |
| calendar_week+cal       | 26112 |            100 |     12.533 |      17.096 |  -1.423 |         4.609 |        58.72  |        21.894 |      9.925 |
| persistence             | 26112 |            100 |      8.356 |      10.795 |  -0.53  |         2.366 |        72.729 |        18.224 |      5.118 |
| persistence+cal         | 26112 |            100 |      8.356 |      10.795 |  -0.53  |         2.128 |        81.775 |        16.086 |      4.634 |
| hist_avg                | 26112 |            100 |     15.066 |      19.451 |  -1.757 |         5.197 |        46.507 |        21.684 |     11.34  |
| hist_avg+cal            | 26112 |            100 |     15.066 |      19.451 |  -1.757 |         5.344 |        47.12  |        20.044 |     11.331 |
| empirical_quantiles     | 26112 |            100 |     17.35  |      22.022 |  -2.122 |         5.529 |        54.228 |        23.68  |     12.049 |
| empirical_quantiles+cal | 26112 |            100 |     17.35  |      22.022 |  -2.122 |         5.432 |        50.368 |        24.957 |     11.702 |
| pucsl_dayahead          | 26112 |            100 |      6.051 |       8.535 |  -0.21  |         1.959 |        69.24  |        14.122 |      4.375 |
| pucsl_dayahead+cal      | 26112 |            100 |      6.051 |       8.535 |  -0.21  |         2.035 |        71.044 |        16.007 |      4.48  |

nMAE % by event:

| event               |     n |   calendar_week |   calendar_week+cal |   empirical_quantiles |   empirical_quantiles+cal |   hist_avg |   hist_avg+cal |   persistence |   persistence+cal |   pucsl_dayahead |   pucsl_dayahead+cal |   smart_persistence |   smart_persistence+cal |
|:--------------------|------:|----------------:|--------------------:|----------------------:|--------------------------:|-----------:|---------------:|--------------:|------------------:|-----------------:|---------------------:|--------------------:|------------------------:|
| poson_2026          |  1536 |           18.8  |               18.8  |                 25.99 |                     25.99 |      24.7  |          24.7  |          7.56 |              7.56 |             3.78 |                 3.78 |                6.31 |                    6.31 |
| rooftop_off_2026_04 | 15360 |           14.59 |               14.59 |                 19.53 |                     19.53 |      16.98 |          16.98 |          8.42 |              8.42 |             6.42 |                 6.42 |                4.69 |                    4.69 |
| rooftop_off_2026_08 |  6144 |            7.07 |                7.07 |                 11.99 |                     11.99 |      10.38 |          10.38 |          8.2  |              8.2  |             6.45 |                 6.45 |                4.88 |                    4.88 |
| vesak_2026          |  3072 |           10.02 |               10.02 |                 12.84 |                     12.84 |      10.07 |          10.07 |          8.74 |              8.74 |             4.53 |                 4.53 |                4.4  |                    4.4  |

## Calibration

Conformal (CQR, each tail separately), per local hour (intraday: per hour and lead band; demand: workdays and rest days apart), recalibrated every issue day on the last 60 days of out-of-sample errors. With adaptive conformal (step 0.1) the tail levels actually used move with recent misses, except misses on curtailment days; `aci_tail_lo/hi` is their mean (nominal 0.1 each).

`calib_cal` = P10-P90 coverage % on the calibration window at the nominal levels (acceptance: 80 +/- 3), mean and min/max over all updates. `calib_raw` = before calibration. **Test coverage** (the honest number) is `cover80_pct` of the `+cal` rows in the tables above. Intraday persistence can stay above 80 %: its errors are one-sided at long leads, and a range must contain its own P50.

| target   | mode      | model                          |   updates |   n_calib_mean |   calib_raw |   calib_cal |   calib_cal_min |   calib_cal_max |   aci_tail_lo |   aci_tail_hi |
|:---------|:----------|:-------------------------------|----------:|---------------:|------------:|------------:|----------------:|----------------:|--------------:|--------------:|
| solar    | day_ahead | empirical_quantiles            |       239 |        2388.75 |      68.288 |      81.35  |          80.984 |          82.002 |         0.105 |         0.13  |
| solar    | day_ahead | hist_avg                       |       239 |        2388.75 |      82.494 |      81.345 |          80.984 |          82.06  |         0.113 |         0.123 |
| solar    | day_ahead | nwp_physical                   |       239 |        2388.75 |      67.539 |      83.604 |          82.038 |          86.651 |         0.119 |         0.234 |
| solar    | day_ahead | persistence                    |       239 |        2388.75 |      77.307 |      81.356 |          80.984 |          82.006 |         0.082 |         0.092 |
| solar    | day_ahead | pucsl_dayahead                 |       239 |        2366.41 |      72.747 |      83.422 |          81.253 |          86.933 |         0.198 |         0.124 |
| solar    | day_ahead | smart_persistence              |       239 |        2388.75 |      75.413 |      81.751 |          80.898 |          82.548 |         0.085 |         0.088 |
| solar    | intraday  | empirical_quantiles            |       240 |       38231.3  |      68.103 |      80.761 |          80.436 |          81.11  |         0.101 |         0.127 |
| solar    | intraday  | hist_avg                       |       240 |       38231.3  |      82.56  |      80.765 |          80.436 |          81.201 |         0.111 |         0.119 |
| solar    | intraday  | nwp_physical                   |       240 |       38231.3  |      68.405 |      82.283 |          81.362 |          83.86  |         0.114 |         0.16  |
| solar    | intraday  | persistence                    |       240 |       38231.3  |      82.029 |      87.608 |          86.236 |          88.526 |         0.166 |         0.141 |
| solar    | intraday  | pucsl_dayahead                 |       240 |       37875.3  |      72.79  |      82.892 |          80.734 |          86.413 |         0.194 |         0.122 |
| solar    | intraday  | smart_persistence              |       240 |       38231.3  |      74.198 |      81.018 |          80.658 |          81.621 |         0.091 |         0.095 |
| demand   | day_ahead | calendar_week (rest day)       |        79 |        1820.66 |      74.798 |      83.821 |          82.5   |          85.863 |         0.091 |         0.107 |
| demand   | day_ahead | calendar_week (workday)        |       160 |        3754.5  |      76.749 |      81.875 |          81.25  |          82.517 |         0.107 |         0.1   |
| demand   | day_ahead | empirical_quantiles (rest day) |        79 |        1820.66 |      69.454 |      85.904 |          83.073 |          88     |         0.128 |         0.128 |
| demand   | day_ahead | empirical_quantiles (workday)  |       160 |        3754.5  |      71.412 |      82.004 |          81.25  |          84.375 |         0.105 |         0.11  |
| demand   | day_ahead | hist_avg (rest day)            |        79 |        1820.66 |      73.571 |      84.347 |          82.656 |          86.83  |         0.139 |         0.109 |
| demand   | day_ahead | hist_avg (workday)             |       160 |        3754.5  |      78.225 |      82.116 |          81.25  |          85.079 |         0.12  |         0.102 |
| demand   | day_ahead | persistence (rest day)         |        79 |        1820.66 |      70.835 |      85.401 |          82.604 |          89.069 |         0.11  |         0.167 |
| demand   | day_ahead | persistence (workday)          |       160 |        3754.5  |      80.595 |      81.881 |          81.25  |          82.658 |         0.09  |         0.08  |
| demand   | day_ahead | pucsl_dayahead (rest day)      |        79 |        1800.3  |      75.684 |      83.965 |          82.5   |          85.714 |         0.105 |         0.11  |
| demand   | day_ahead | pucsl_dayahead (workday)       |       160 |        3729.3  |      73.715 |      81.985 |          81.25  |          82.933 |         0.099 |         0.103 |
| demand   | day_ahead | smart_persistence (rest day)   |        79 |        1820.66 |      67.625 |      83.807 |          82.5   |          85.863 |         0.091 |         0.109 |
| demand   | day_ahead | smart_persistence (workday)    |       160 |        3754.5  |      78.994 |      81.882 |          81.25  |          82.686 |         0.094 |         0.091 |
| demand   | intraday  | calendar_week (rest day)       |       118 |       29079.9  |      75.43  |      81.973 |          80.952 |          83.542 |         0.084 |         0.099 |
| demand   | intraday  | calendar_week (workday)        |       199 |       60241    |      76.629 |      81.032 |          80.488 |          81.432 |         0.109 |         0.1   |
| demand   | intraday  | empirical_quantiles (rest day) |       118 |       29079.9  |      69.581 |      84.477 |          81.448 |          86.95  |         0.11  |         0.14  |
| demand   | intraday  | empirical_quantiles (workday)  |       199 |       60241    |      71.443 |      81.186 |          80.488 |          83.895 |         0.106 |         0.108 |
| demand   | intraday  | hist_avg (rest day)            |       118 |       29079.9  |      73.527 |      82.669 |          80.952 |          84.722 |         0.122 |         0.106 |
| demand   | intraday  | hist_avg (workday)             |       199 |       60241    |      78.084 |      81.336 |          80.488 |          84.81  |         0.125 |         0.098 |
| demand   | intraday  | persistence (rest day)         |       118 |       29079.9  |      74.013 |      84.809 |          84.368 |          85.527 |         0.113 |         0.126 |
| demand   | intraday  | persistence (workday)          |       199 |       60241    |      73.348 |      84.727 |          84.349 |          85.227 |         0.112 |         0.128 |
| demand   | intraday  | pucsl_dayahead (rest day)      |       118 |       28754.4  |      75.787 |      82.079 |          80.952 |          83.333 |         0.093 |         0.098 |
| demand   | intraday  | pucsl_dayahead (workday)       |       199 |       59847.3  |      73.793 |      81.118 |          80.488 |          82.057 |         0.093 |         0.101 |
| demand   | intraday  | smart_persistence (rest day)   |       118 |       29079.9  |      70.728 |      80.912 |          80.596 |          81.231 |         0.095 |         0.097 |
| demand   | intraday  | smart_persistence (workday)    |       199 |       60241    |      75.167 |      80.496 |          80.369 |          80.663 |         0.096 |         0.094 |

## Surplus and curtailment probability

### How the surplus is built

- `surplus = solar + must_run - demand + margin` (MW). Solar and demand are the calibrated
  forecasts named in the config; the margin is a reserve, so it makes the cut larger.
- **must_run**: the 5th percentile of non-solar generation (total demand - solar) between 10:00
  and 14:00 local, over the 12 months before each test month, for that month's season (scope.md
  §6). Recomputed every month from training data only.
- **Scenarios**: 1000 joint draws. Each forecast's P10/P50/P90 becomes a split normal (normal curve
  through P50, spread below set by P10, above by P90; solar cut at 0). Solar and demand errors are
  linked by a Gaussian copula (correlation `rho`). Day-ahead draws are **whole-day paths**: errors
  follow an AR(1) from slot to slot (`phi`). Both are measured on the calibration window.
- **curtail_prob** = share of scenarios with surplus > 0. **required_mw** = the 0.9 quantile
  of the scenarios, at least 0: the cut that covers 90 out of 100 scenarios.
- **Two warning levels**, each needing at least 2 consecutive daylight slots. Both are fixed
  by definition, not tuned: **watch** = required_mw > 0 (risk level 0.9); **cut likely** =
  P50 surplus > 0. The size of the cut is required_mw at both levels.
- **Main yardstick: the known event list** (scope.md §7).
- **Secondary yardstick: observed surplus** = `must_run - (non_solar - missing_rooftop) + margin`,
  where `missing_rooftop` = our weather-based rooftop estimate minus PUCSL's series, counted
  only in slots where that shortfall exceeds 2 x the estimate's nMAE; same rule every day.
  `observed_raw` leaves it out. Both are partly circular: they use the same must_run as the
  forecast, and our own rooftop estimate (scope.md §6).
- **violation_pct**: daytime slots where the observed surplus exceeded `required_mw`.
- **brier**: mean squared gap between curtail_prob and "observed surplus > 0" (0 is perfect).

Forecasts used: day_ahead: solar `nwp_physical+cal`, demand `smart_persistence+cal`; intraday: solar `smart_persistence+cal`, demand `smart_persistence+cal`

must_run and error dependence per test month (day-ahead):

| month   |   must_run_mw |   rho |   phi_solar |   phi_demand |
|:--------|--------------:|------:|------------:|-------------:|
| 2026-04 |        745    | 0.195 |       0.938 |        0.963 |
| 2026-05 |        863    | 0.129 |       0.957 |        0.977 |
| 2026-06 |        828.35 | 0.177 |       0.955 |        0.975 |
| 2026-07 |        821    | 0.244 |       0.947 |        0.963 |
| 2026-08 |        810.7  | 0.226 |       0.94  |        0.954 |
| 2026-09 |        816.7  | 0.17  |       0.946 |        0.947 |
| 2026-10 |        787.5  | 0.299 |       0.951 |        0.946 |
| 2026-11 |        831.15 | 0.325 |       0.957 |        0.948 |

**Do the day paths behave like real days?** If slots were independent, errors would cancel over the day and the daily total would look far too certain. Share of normal days whose actual total falls inside the P10-P90 of the path totals (target 80 %):

| daily total   | draws             |   days |   inside_p10_p90_pct |   mean_width_mwh |
|:--------------|:------------------|-------:|---------------------:|-----------------:|
| solar         | AR(1) paths       |    213 |               82.16  |         3121.18  |
| solar         | independent slots |    213 |               22.535 |          702.753 |
| demand        | AR(1) paths       |    213 |               81.221 |         6819.68  |
| demand        | independent slots |    213 |               15.023 |         1136.49  |

### Range width and coverage of the forecasts that feed the surplus

Normal test days. Width = mean P90 - P10, % of installed capacity (solar) or of mean demand (demand). Coverage target 80 %.

By day type:

| day type   |   demand day_ahead: cover |   demand day_ahead: width |   demand intraday: cover |   demand intraday: width |   solar day_ahead: cover |   solar day_ahead: width |   solar intraday: cover |   solar intraday: width |
|:-----------|--------------------------:|--------------------------:|-------------------------:|-------------------------:|-------------------------:|-------------------------:|------------------------:|------------------------:|
| holiday    |                      68.5 |                      23.1 |                     72.3 |                     13.3 |                     94.3 |                     15.3 |                    79.4 |                    12.2 |
| poya       |                      67.8 |                      20.8 |                     69.9 |                     13.1 |                     84.4 |                     13.8 |                    72.9 |                    12.2 |
| weekend    |                      78.9 |                      22.7 |                     80.5 |                     13.4 |                     79.5 |                     13   |                    81.1 |                    11.3 |
| workday    |                      79.7 |                      18.1 |                     79.5 |                     12.5 |                     81.1 |                     13.1 |                    79.9 |                    11.3 |

By intraday lead band:

| intraday lead band   |   demand intraday: cover |   demand intraday: width |   solar intraday: cover |   solar intraday: width |
|:---------------------|-------------------------:|-------------------------:|------------------------:|------------------------:|
| 0-1 h                |                     79.5 |                      7.3 |                    80.3 |                     6.8 |
| 1-2 h                |                     79.3 |                     12.2 |                    79.8 |                    10.4 |
| 2-4 h                |                     78.9 |                     15.8 |                    80   |                    14.1 |

By local hour:

|   local hour |   demand day_ahead: cover |   demand day_ahead: width |   demand intraday: cover |   demand intraday: width |   solar day_ahead: cover |   solar day_ahead: width |   solar intraday: cover |   solar intraday: width |
|-------------:|--------------------------:|--------------------------:|-------------------------:|-------------------------:|-------------------------:|-------------------------:|------------------------:|------------------------:|
|            0 |                      78.6 |                      14.9 |                     79.5 |                     13.1 |                    nan   |                    nan   |                   nan   |                   nan   |
|            1 |                      80.4 |                      14.4 |                     79.8 |                     10.3 |                    nan   |                    nan   |                   nan   |                   nan   |
|            2 |                      81.7 |                      13.8 |                     79.6 |                      7.5 |                    nan   |                    nan   |                   nan   |                   nan   |
|            3 |                      80.2 |                      13   |                     79.7 |                      4.3 |                    nan   |                    nan   |                   nan   |                   nan   |
|            4 |                      80.6 |                      12.2 |                     80.5 |                      4   |                    nan   |                    nan   |                   nan   |                   nan   |
|            5 |                      80.7 |                      13.8 |                     80.4 |                      6   |                    nan   |                    nan   |                   nan   |                   nan   |
|            6 |                      80.8 |                      13.4 |                     80.4 |                      6.5 |                     91.8 |                      8.3 |                    91   |                     4.4 |
|            7 |                      80.2 |                      14.9 |                     79.4 |                     11   |                     88.6 |                     10.9 |                    78   |                     8.1 |
|            8 |                      77.3 |                      19.6 |                     77.8 |                     14.3 |                     84.5 |                     13.6 |                    79   |                    13.5 |
|            9 |                      75.5 |                      25.8 |                     77.7 |                     17.6 |                     81.5 |                     15.9 |                    79.8 |                    16.2 |
|           10 |                      77.7 |                      28.6 |                     79.1 |                     19.3 |                     81.6 |                     18.8 |                    79.5 |                    17.1 |
|           11 |                      76.4 |                      33.7 |                     78.7 |                     20.2 |                     79.3 |                     19.5 |                    79.3 |                    14.8 |
|           12 |                      76.5 |                      31.8 |                     79.2 |                     19.9 |                     79   |                     17.8 |                    78   |                    12.3 |
|           13 |                      76.5 |                      28.8 |                     79.5 |                     20.1 |                     78.4 |                     15.1 |                    78.9 |                    11.4 |
|           14 |                      77.3 |                      26   |                     78.7 |                     22.5 |                     77.8 |                     12.4 |                    80.2 |                    11.1 |
|           15 |                      78.4 |                      24.7 |                     78.3 |                     21.5 |                     78.1 |                      9.5 |                    80.9 |                     9.6 |
|           16 |                      76.8 |                      21.5 |                     78.8 |                     19.4 |                     78.3 |                      6   |                    82   |                     6.5 |
|           17 |                      76.4 |                      16.8 |                     78.5 |                     16.8 |                     78.9 |                      3.3 |                    79.9 |                     3.9 |
|           18 |                      78.3 |                      17.4 |                     79.3 |                     15.9 |                    nan   |                    nan   |                   nan   |                   nan   |
|           19 |                      79.8 |                      18.5 |                     79.9 |                     12.9 |                    nan   |                    nan   |                   nan   |                   nan   |
|           20 |                      79   |                      17.4 |                     79.5 |                      8.4 |                    nan   |                    nan   |                   nan   |                   nan   |
|           21 |                      79.5 |                      17.2 |                     79   |                      6.2 |                    nan   |                    nan   |                   nan   |                   nan   |
|           22 |                      80.1 |                      16.6 |                     78   |                      5.2 |                    nan   |                    nan   |                   nan   |                   nan   |
|           23 |                      80.2 |                      15.5 |                     78.6 |                      4.7 |                    nan   |                    nan   |                   nan   |                   nan   |

### Scores (daytime slots)

| mode      | group                  |      n |   observed_pos_pct |   observed_raw_pos_pct |   flag_slots_pct |   mean_prob |   brier |   violation_pct |   mean_exceed_mw |   mean_required_mw_when_cut |
|:----------|:-----------------------|-------:|-------------------:|-----------------------:|-----------------:|------------:|--------:|----------------:|-----------------:|----------------------------:|
| day_ahead | normal days            |   9409 |              9.81  |                  5.93  |           34.488 |       0.154 |   0.074 |           1.828 |           94.442 |                     329.612 |
| day_ahead | cut days (no blackout) |    760 |             50.921 |                 20.658 |           62.632 |       0.402 |   0.181 |          18.684 |          237.867 |                     580.632 |
| intraday  | normal days            | 150544 |              9.81  |                  5.93  |           24.452 |       0.106 |   0.061 |           3.753 |          110.685 |                     221.965 |
| intraday  | cut days (no blackout) |  12160 |             50.921 |                 20.658 |           54.704 |       0.408 |   0.124 |          21.316 |          134.239 |                     468.104 |

### Do the remaining scope.md §8 proposals hold?

Day-ahead, normal test days. Tolerances were set before looking at the result.

| proposal             | check                                                  |   value | target                         | holds   |
|:---------------------|:-------------------------------------------------------|--------:|:-------------------------------|:--------|
| tails (split normal) | solar: inside P25-P75, %                               |  50.983 | 50 +/- 5                       | yes     |
| tails (split normal) | solar: inside P5-P95, %                                |  91.859 | 90 +/- 3                       | yes     |
| tails (split normal) | solar: inside P2-P98, %                                |  94.76  | 96 +/- 3                       | yes     |
| tails (split normal) | demand: inside P25-P75, %                              |  53.534 | 50 +/- 5                       | yes     |
| tails (split normal) | demand: inside P5-P95, %                               |  86.692 | 90 +/- 3                       | NO      |
| tails (split normal) | demand: inside P2-P98, %                               |  91.671 | 96 +/- 3                       | NO      |
| 1000 scenarios       | required_mw vs 5000 draws, mean gap, MW                |  14.007 | <= 25                          | yes     |
| 1000 scenarios       | watch: same answer as 5000 draws, % of days            |  97.908 | >= 95                          | yes     |
| 1000 scenarios       | cut_likely: same answer as 5000 draws, % of days       |  98.745 | >= 95                          | yes     |
| copula link          | solar - demand inside P10-P90 (daylight), with link, % |  81.082 | 80 +/- 3                       | yes     |
| copula link          | the same without the link, %                           |  85.397 | further from 80 than with link | yes     |

### Would C1 have flagged the cuts? (day-ahead, issued 18:00 the day before)

**Known events (main yardstick).** Blackout / unusable days are left out.

| level      | rule            | cut days hit   |   hit % |   events hit | normal days flagged   |   false alarm % |
|:-----------|:----------------|:---------------|--------:|-------------:|:----------------------|----------------:|
| watch      | required_mw > 0 | 17 of 17       | 100     |            4 | 170 of 213            |          79.812 |
| cut likely | P50 surplus > 0 | 12 of 17       |  70.588 |            4 | 71 of 213             |          33.333 |

By event (days reaching each level):

| event               |   days |   watch |   cut_likely | blackout   |   observed_flag |   max_prob |   peak_required_mw |
|:--------------------|-------:|--------:|-------------:|:-----------|----------------:|-----------:|-------------------:|
| rooftop_off_2025_04 |      9 |       9 |            8 | True       |               5 |      0.885 |           1029.75  |
| rooftop_off_2026_04 |     10 |      10 |            7 | False      |               9 |      1     |           1552.39  |
| vesak_2026          |      2 |       2 |            2 | False      |               2 |      0.964 |           1206.46  |
| poson_2026          |      1 |       1 |            1 | False      |               1 |      0.634 |            613.034 |
| rooftop_off_2026_08 |      4 |       4 |            2 | False      |               4 |      0.995 |            978.815 |
| blackout_2026_10    |      7 |       5 |            1 | True       |               1 |      0.879 |            773.219 |

**Sensitivity: other day-ahead solar forecasts** (the one used was chosen on Oct 2025 - Mar 2026, see `calibration_select`):

| day-ahead solar     |   solar CRPS % |   watch hit % |   watch false % |   cut likely hit % |   cut likely false % |
|:--------------------|---------------:|--------------:|----------------:|-------------------:|---------------------:|
| nwp_physical (used) |          3.603 |       100     |          79.812 |             70.588 |               33.333 |
| smart_persistence   |          4.292 |        82.353 |          78.873 |             58.824 |               24.413 |
| empirical_quantiles |          4.017 |        94.118 |          78.404 |             70.588 |               25.352 |

**Observed surplus (secondary).** Same two-slot rule on the rebuilt surplus: 34 % of normal days and 94 % of cut days (without the rooftop add-back: 18 % and 53 %).

**Threshold sweep**, one setting changed at a time (test window, blackout days left out). For information only: the two levels are fixed by definition and must not be picked from this table, which is the test set.

| changed           |   risk |   min_mw |   min_slots |   cut_days_hit |   cut_days |   hit_pct |   events_hit |   events |   false_alarm_pct |   normal_days |
|:------------------|-------:|---------:|------------:|---------------:|-----------:|----------:|-------------:|---------:|------------------:|--------------:|
| risk level        |   0.5  |        0 |           2 |             12 |         17 |    70.588 |            4 |        4 |            33.333 |           213 |
| risk level        |   0.6  |        0 |           2 |             13 |         17 |    76.471 |            4 |        4 |            44.131 |           213 |
| risk level        |   0.7  |        0 |           2 |             14 |         17 |    82.353 |            4 |        4 |            57.277 |           213 |
| risk level        |   0.8  |        0 |           2 |             15 |         17 |    88.235 |            4 |        4 |            69.953 |           213 |
| risk level        |   0.9  |        0 |           2 |             17 |         17 |   100     |            4 |        4 |            79.812 |           213 |
| risk level        |   0.95 |        0 |           2 |             17 |         17 |   100     |            4 |        4 |            86.385 |           213 |
| smallest cut, MW  |   0.9  |      100 |           2 |             15 |         17 |    88.235 |            4 |        4 |            68.545 |           213 |
| smallest cut, MW  |   0.9  |      200 |           2 |             14 |         17 |    82.353 |            4 |        4 |            53.052 |           213 |
| smallest cut, MW  |   0.9  |      300 |           2 |             13 |         17 |    76.471 |            4 |        4 |            40.376 |           213 |
| smallest cut, MW  |   0.9  |      500 |           2 |             11 |         17 |    64.706 |            3 |        4 |            27.7   |           213 |
| consecutive slots |   0.9  |        0 |           1 |             17 |         17 |   100     |            4 |        4 |            81.69  |           213 |
| consecutive slots |   0.9  |        0 |           4 |             17 |         17 |   100     |            4 |        4 |            77.465 |           213 |
| consecutive slots |   0.9  |        0 |           8 |             15 |         17 |    88.235 |            4 |        4 |            66.667 |           213 |

Day by day:

| date_local   | event               | outage   | watch   | cut_likely   |   max_prob |   peak_required_mw |   required_mwh |   peak_observed_mw | observed_flag   |
|:-------------|:--------------------|:---------|:--------|:-------------|-----------:|-------------------:|---------------:|-------------------:|:----------------|
| 2025-04-13   | rooftop_off_2025_04 | True     | True    | True         |      0.754 |            996.446 |       6102     |            155     | True            |
| 2025-04-14   | rooftop_off_2025_04 | True     | True    | True         |      0.885 |            810.487 |       5287.6   |            164     | True            |
| 2025-04-15   | rooftop_off_2025_04 | True     | True    | True         |      0.586 |            487.637 |       1608.43  |            188     | True            |
| 2025-04-16   | rooftop_off_2025_04 | True     | True    | True         |      0.58  |            517.211 |       1701.35  |            125     | True            |
| 2025-04-17   | rooftop_off_2025_04 | True     | True    | True         |      0.579 |            498.748 |       1636.16  |            -95     | False           |
| 2025-04-18   | rooftop_off_2025_04 | True     | True    | True         |      0.849 |            920.59  |       5893.4   |            -93     | False           |
| 2025-04-19   | rooftop_off_2025_04 | True     | True    | False        |      0.329 |            526.539 |       2405.38  |            -70     | False           |
| 2025-04-20   | rooftop_off_2025_04 | True     | True    | True         |      0.853 |           1029.75  |       6476.4   |             18     | True            |
| 2025-04-21   | rooftop_off_2025_04 | True     | True    | True         |      0.601 |            563.477 |       1937.04  |           -368     | False           |
| 2026-04-10   | rooftop_off_2026_04 | False    | True    | False        |      0.251 |            134.465 |        267.102 |           -128     | False           |
| 2026-04-11   | rooftop_off_2026_04 | False    | True    | False        |      0.511 |            431.761 |       1683.8   |             48.093 | True            |
| 2026-04-12   | rooftop_off_2026_04 | False    | True    | True         |      0.747 |            664.608 |       2988.5   |            725.969 | True            |
| 2026-04-13   | rooftop_off_2026_04 | False    | True    | True         |      0.981 |           1187.58  |       6547.79  |            448.566 | True            |
| 2026-04-14   | rooftop_off_2026_04 | False    | True    | True         |      0.984 |           1238.71  |       7802.68  |            784.853 | True            |
| 2026-04-15   | rooftop_off_2026_04 | False    | True    | False        |      0.229 |            105.679 |         95.18  |            712.478 | True            |
| 2026-04-16   | rooftop_off_2026_04 | False    | True    | True         |      0.999 |           1046.04  |       5910.26  |            798.312 | True            |
| 2026-04-17   | rooftop_off_2026_04 | False    | True    | True         |      1     |           1062.79  |       6002.24  |            488.274 | True            |
| 2026-04-18   | rooftop_off_2026_04 | False    | True    | True         |      0.758 |            789.125 |       3353.63  |            102     | True            |
| 2026-04-19   | rooftop_off_2026_04 | False    | True    | True         |      1     |           1552.39  |      11323.9   |            179     | True            |
| 2026-05-01   | vesak_2026          | False    | True    | True         |      0.854 |            856.582 |       5612.01  |            592.449 | True            |
| 2026-05-02   | vesak_2026          | False    | True    | True         |      0.964 |           1206.46  |       7962.47  |            380.958 | True            |
| 2026-06-29   | poson_2026          | False    | True    | True         |      0.634 |            613.034 |       2043.09  |            654.695 | True            |
| 2026-08-27   | rooftop_off_2026_08 | False    | True    | True         |      0.955 |            595.998 |       1816.79  |            634.88  | True            |
| 2026-08-28   | rooftop_off_2026_08 | False    | True    | False        |      0.219 |            111.202 |         66.562 |            283.371 | True            |
| 2026-08-29   | rooftop_off_2026_08 | False    | True    | False        |      0.438 |            271.563 |        471.117 |            490.935 | True            |
| 2026-08-30   | rooftop_off_2026_08 | False    | True    | True         |      0.995 |            978.815 |       5148.14  |            768.913 | True            |
| 2026-10-17   | blackout_2026_10    | True     | True    | False        |      0.429 |            325.502 |        836.702 |           2431.64  | True            |
| 2026-10-18   | blackout_2026_10    | True     | True    | True         |      0.879 |            773.219 |       4121.15  |            -92.5   | False           |
| 2026-10-19   | blackout_2026_10    | True     | True    | False        |      0.18  |            106.96  |         82.548 |           -371.5   | False           |
| 2026-10-20   | blackout_2026_10    | True     | True    | False        |      0.117 |             24.822 |          8.724 |           -247.5   | False           |
| 2026-10-21   | blackout_2026_10    | True     | False   | False        |      0.014 |              0     |          0     |           -282.5   | False           |
| 2026-10-22   | blackout_2026_10    | True     | False   | False        |      0     |              0     |          0     |           -624.5   | False           |
| 2026-10-23   | blackout_2026_10    | True     | True    | False        |      0.102 |              3.955 |          1.852 |           -315.5   | False           |

Reading the event table:

- **Apr 2025 and Oct 2026** are outage-flagged: data there is not a normal balance (no PUCSL rooftop series in Apr 2025; a collapsed grid on 17 Oct 2026), so they do not count in the hit rate.
- **Vesak 2026**: feeder cuts may not show in PUCSL's rooftop series (scope.md §7).
- The demand baseline copies the latest similar day. That causes misses on the first low-demand day, and some hits (2 May, 16 Apr, 30 Aug 2026) come from copying a low-demand cut day just before. Calendar-aware models are M5's job.

![rooftop_off_2025_04](event_rooftop_off_2025_04.png)

![rooftop_off_2026_04](event_rooftop_off_2026_04.png)

![vesak_2026](event_vesak_2026.png)

![poson_2026](event_poson_2026.png)

![rooftop_off_2026_08](event_rooftop_off_2026_08.png)

![blackout_2026_10](event_blackout_2026_10.png)

Whole-day surplus paths written as 239 `forecast_scenarios.v1` messages for C4 (`surplus_day_ahead.forecast_scenarios.v1.jsonl`); the matching solar and demand paths are in `paths_day_ahead.npz` (rows as in `surplus_day_ahead.parquet`).

Day-ahead surplus forecasts written as 239 `forecast.v1` messages (target `surplus`, plant `SYSTEM`, MW) to `data/c1/runs/<config>/surplus_day_ahead.forecast.v1.jsonl`. `required_mw` is not in the v1 schema; it stays in `surplus_day_ahead.parquet` (at risk level 0.9 it equals max(0, P90)).

## Rooftop series

### Join at 2025-07-11 (own estimate before, PUCSL after)

Mean daily rooftop energy, 28 normal days each side: 6167 MWh before, 6052 MWh after. Our estimate alone changes by -25 MWh over the same days (weather), so the join itself adds **-89 MWh/day (-1.4 %)**. PUCSL / estimate in the month after: 0.99. No step worth correcting.

![rooftop join](rooftop_join.png)

Fit quality vs PUCSL (% of rooftop capacity, daytime): fit window nMAE 4.4, bias +0.2; later check window nMAE 5.0, bias +3.4.

### What the location weights mean

rooftop MW = rooftop capacity x sum over points (weight x GHI / 1000). The weights are fitted (non-negative least squares) to PUCSL's series. Their **sum** is an effective performance ratio and is stable across quarters. The **split** between points is not: irradiance at nearby points moves together, so the fit can trade one point for another with almost no change in error, and zero weights mean 'adds nothing beyond the others', not 'no panels there'. Read the weights as a weather index, not as where panels are; do not report them as a regional breakdown.

| point                   |   2025Q3 |   2025Q4 |   2026Q1 |   full fit |
|:------------------------|---------:|---------:|---------:|-----------:|
| anuradhapura            |    0     |    0     |    0     |      0     |
| colombo                 |    0.109 |    0.252 |    0.21  |      0.201 |
| gampaha                 |    0.06  |    0.087 |    0.017 |      0.049 |
| hambantota              |    0.144 |    0.129 |    0.195 |      0.2   |
| jaffna                  |    0.182 |    0.132 |    0.076 |      0.112 |
| kandy                   |    0.007 |    0.068 |    0.101 |      0.05  |
| kurunegala              |    0.061 |    0.06  |    0.114 |      0.061 |
| puttalam                |    0.171 |    0.064 |    0     |      0.072 |
| sum (performance ratio) |    0.734 |    0.792 |    0.713 |      0.745 |

### Data gaps and possible forced cuts

PUCSL rooftop series is 0 all day on sunny days (treated as data gaps, solar not scored): 2025-12-21, 2026-03-19, 2026-07-01, 2026-08-16.

Other days where PUCSL rooftop energy is < 75 % of the weather estimate and no event is tagged (candidates only; may be cloud the reanalysis missed):

| date_local   |   pucsl_mwh |   estimate_mwh |   ratio |
|:-------------|------------:|---------------:|--------:|
| 2026-08-03   |     1184.5  |        7007.75 |    0.17 |
| 2026-09-20   |     3481.25 |        7237.18 |    0.48 |
| 2026-06-22   |     4522.5  |        8285.72 |    0.55 |
| 2026-04-24   |     4921.25 |        8724.8  |    0.56 |
| 2026-11-14   |     3645.5  |        5933.73 |    0.61 |
| 2026-09-16   |     5811    |        8784.26 |    0.66 |
| 2025-11-06   |     4760    |        7185.79 |    0.66 |
| 2026-05-12   |     5310.75 |        7845.29 |    0.68 |
| 2026-10-29   |     6720.5  |        9777.07 |    0.69 |
| 2026-10-28   |     6716.75 |        9556.91 |    0.7  |
| 2026-06-13   |     7347.75 |       10344.6  |    0.71 |
| 2026-01-08   |     3615    |        5064.61 |    0.71 |
| 2026-10-15   |     5293.5  |        7313.32 |    0.72 |
| 2025-10-25   |     3673.25 |        5068.79 |    0.72 |
| 2026-06-27   |     7213.75 |        9897.8  |    0.73 |
| 2026-06-17   |     7125.75 |        9763.66 |    0.73 |
| 2026-08-04   |     5534.75 |        7574.01 |    0.73 |
| 2026-06-16   |     7832    |       10626.5  |    0.74 |
| 2026-07-04   |     6522.75 |        8791.97 |    0.74 |
| 2026-05-22   |     5866.5  |        7859.11 |    0.75 |

