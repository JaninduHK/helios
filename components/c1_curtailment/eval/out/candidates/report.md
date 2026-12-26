# C1 backtest `candidates`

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
| gbm_quantile            | 9409 |        100     |      4.47  |       6.668 |   0.183 |         1.466 |        62.493 |         8.703 |      3.243 |
| gbm_quantile+cal        | 9409 |        100     |      4.47  |       6.668 |   0.183 |         1.375 |        80.019 |        13.12  |      3.008 |
| nn_quantile             | 9409 |        100     |      4.295 |       6.475 |   0.206 |         1.384 |        82.315 |        12.713 |      3.11  |
| nn_quantile+cal         | 9409 |        100     |      4.295 |       6.475 |   0.206 |         1.356 |        80.03  |        12.974 |      2.999 |
| chronos2                | 9409 |        100     |      3.902 |       5.935 |   0.273 |         1.269 |        81.964 |        12.823 |      2.86  |
| chronos2+cal            | 9409 |        100     |      3.902 |       5.935 |   0.273 |         1.296 |        79.637 |        13.988 |      2.915 |

CRPS change against `nwp_physical+cal` in % (negative = better); p5-p95 from resampled weeks. A range that crosses 0 is no clear difference.

| model                   |    n |   crps_pct |   nwp_physical+cal on same rows |   change_pct |      p5 |     p95 |
|:------------------------|-----:|-----------:|--------------------------------:|-------------:|--------:|--------:|
| chronos2+cal            | 9409 |      2.915 |                           3.603 |      -19.106 | -24.85  | -13.423 |
| nn_quantile+cal         | 9409 |      2.999 |                           3.603 |      -16.766 | -21.336 | -12.279 |
| gbm_quantile+cal        | 9409 |      3.008 |                           3.603 |      -16.536 | -20.94  | -12.147 |
| pucsl_dayahead+cal      | 9320 |      3.566 |                           3.615 |       -1.355 |  -9.541 |   7.748 |
| empirical_quantiles+cal | 9409 |      4.017 |                           3.603 |       11.482 |   3.307 |  19.608 |
| hist_avg+cal            | 9409 |      4.035 |                           3.603 |       11.98  |   3.715 |  20.503 |
| smart_persistence+cal   | 9409 |      4.292 |                           3.603 |       19.119 |   8.393 |  29.98  |
| persistence+cal         | 9409 |      4.401 |                           3.603 |       22.144 |  10.817 |  34.874 |

Computing time for the whole walk-forward (all monthly fits, forecasts and calibration windows), seconds:

| model               |   seconds |
|:--------------------|----------:|
| smart_persistence   |       0.2 |
| persistence         |       0.2 |
| hist_avg            |       0.2 |
| empirical_quantiles |       0   |
| nwp_physical        |       0.4 |
| pucsl_dayahead      |       0.1 |
| gbm_quantile        |      89.1 |
| nn_quantile         |      15.6 |
| chronos2            |     109.6 |

nMAE % by season:

| season          |    n |   chronos2 |   chronos2+cal |   empirical_quantiles |   empirical_quantiles+cal |   gbm_quantile |   gbm_quantile+cal |   hist_avg |   hist_avg+cal |   nn_quantile |   nn_quantile+cal |   nwp_physical |   nwp_physical+cal |   persistence |   persistence+cal |   pucsl_dayahead |   pucsl_dayahead+cal |   smart_persistence |   smart_persistence+cal |
|:----------------|-----:|-----------:|---------------:|----------------------:|--------------------------:|---------------:|-------------------:|-----------:|---------------:|--------------:|------------------:|---------------:|-------------------:|--------------:|------------------:|-----------------:|---------------------:|--------------------:|------------------------:|
| SW_monsoon      | 6409 |       3.48 |           3.48 |                  5.03 |                      5.03 |           4.09 |               4.09 |       5.13 |           5.13 |          3.87 |              3.87 |           5.94 |               5.94 |          5.07 |              5.07 |             6.3  |                 6.3  |                5.11 |                    5.11 |
| inter_monsoon_1 |  891 |       4.28 |           4.28 |                  6.64 |                      6.64 |           5.59 |               5.59 |       6.42 |           6.42 |          5.88 |              5.88 |           7.51 |               7.51 |          5.85 |              5.85 |             4.42 |                 4.42 |                6.31 |                    6.31 |
| inter_monsoon_2 | 2109 |       5.03 |           5.03 |                  6.98 |                      6.98 |           5.15 |               5.15 |       7.3  |           7.3  |          4.9  |              4.9  |           5.52 |               5.52 |          7.05 |              7.05 |             5.08 |                 5.08 |                7.32 |                    7.32 |

nMAE % by day_kind:

| day_kind   |    n |   chronos2 |   chronos2+cal |   empirical_quantiles |   empirical_quantiles+cal |   gbm_quantile |   gbm_quantile+cal |   hist_avg |   hist_avg+cal |   nn_quantile |   nn_quantile+cal |   nwp_physical |   nwp_physical+cal |   persistence |   persistence+cal |   pucsl_dayahead |   pucsl_dayahead+cal |   smart_persistence |   smart_persistence+cal |
|:-----------|-----:|-----------:|---------------:|----------------------:|--------------------------:|---------------:|-------------------:|-----------:|---------------:|--------------:|------------------:|---------------:|-------------------:|--------------:|------------------:|-----------------:|---------------------:|--------------------:|------------------------:|
| holiday    |  176 |       2.95 |           2.95 |                  4.55 |                      4.55 |           3.04 |               3.04 |       4.49 |           4.49 |          2.99 |              2.99 |           5.34 |               5.34 |          5.14 |              5.14 |             3.98 |                 3.98 |                5.13 |                    5.13 |
| poya       |  262 |       5.21 |           5.21 |                  6.53 |                      6.53 |           5.34 |               5.34 |       6.06 |           6.06 |          5.05 |              5.05 |           7.05 |               7.05 |          6.74 |              6.74 |             3.44 |                 3.44 |                7.06 |                    7.06 |
| weekend    | 2389 |       4.38 |           4.38 |                  5.43 |                      5.43 |           4.66 |               4.66 |       5.34 |           5.34 |          4.52 |              4.52 |           6.48 |               6.48 |          5.51 |              5.51 |             5.31 |                 5.31 |                5.68 |                    5.68 |
| workday    | 6582 |       3.7  |           3.7  |                  5.68 |                      5.68 |           4.4  |               4.4  |       5.9  |           5.9  |          4.22 |              4.22 |           5.8  |               5.8  |          5.59 |              5.59 |             6.18 |                 6.18 |                5.69 |                    5.69 |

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
| gbm_quantile            | 1061 |            100 |      8.969 |      12.597 |  -0.063 |         3.345 |        39.868 |        10.844 |      7.183 |
| gbm_quantile+cal        | 1061 |            100 |      8.969 |      12.597 |  -0.063 |         2.904 |        57.87  |        15.075 |      6.402 |
| nn_quantile             | 1061 |            100 |      9.582 |      13.176 |  -0.112 |         3.58  |        50.707 |        12.354 |      7.667 |
| nn_quantile+cal         | 1061 |            100 |      9.582 |      13.176 |  -0.112 |         3.197 |        53.817 |        13.14  |      6.942 |
| chronos2                | 1061 |            100 |      8.702 |      12.451 |  -0.051 |         3.105 |        55.608 |        14.54  |      6.736 |
| chronos2+cal            | 1061 |            100 |      8.702 |      12.451 |  -0.051 |         3.001 |        55.891 |        16.893 |      6.58  |

nMAE % by event:

| event               |   n |   chronos2 |   chronos2+cal |   empirical_quantiles |   empirical_quantiles+cal |   gbm_quantile |   gbm_quantile+cal |   hist_avg |   hist_avg+cal |   nn_quantile |   nn_quantile+cal |   nwp_physical |   nwp_physical+cal |   persistence |   persistence+cal |   pucsl_dayahead |   pucsl_dayahead+cal |   smart_persistence |   smart_persistence+cal |
|:--------------------|----:|-----------:|---------------:|----------------------:|--------------------------:|---------------:|-------------------:|-----------:|---------------:|--------------:|------------------:|---------------:|-------------------:|--------------:|------------------:|-----------------:|---------------------:|--------------------:|------------------------:|
| blackout_2026_10    | 301 |       7.9  |           7.9  |                  9.37 |                      9.37 |           7.09 |               7.09 |       8.99 |           8.99 |          6.68 |              6.68 |           7.12 |               7.12 |         11.01 |             11.01 |             7.62 |                 7.62 |                8.88 |                    8.88 |
| poson_2026          |  45 |      19.97 |          19.97 |                 19.48 |                     19.48 |          22.43 |              22.43 |      18.74 |          18.74 |         22.93 |             22.93 |          25.27 |              25.27 |         19.79 |             19.79 |             3.63 |                 3.63 |               19.83 |                   19.83 |
| rooftop_off_2026_04 | 449 |       7.88 |           7.88 |                 11.86 |                     11.86 |           9.76 |               9.76 |      11.13 |          11.13 |         10.6  |             10.6  |          13.29 |              13.29 |          6.56 |              6.56 |             6.18 |                 6.18 |                9.21 |                    9.21 |
| rooftop_off_2026_08 | 176 |      11.02 |          11.02 |                 10.01 |                     10.01 |           8.7  |               8.7  |       8.24 |           8.24 |          9.95 |              9.95 |          14.35 |              14.35 |          4.48 |              4.48 |             5.32 |                 5.32 |                7.04 |                    7.04 |
| vesak_2026          |  90 |       5.31 |           5.31 |                  5.27 |                      5.27 |           5.07 |               5.07 |       4.46 |           4.46 |          6.84 |              6.84 |          10.69 |              10.69 |          4.58 |              4.58 |             2.39 |                 2.39 |                4.78 |                    4.78 |

## solar — intraday

| model                   |      n |   coverage_pct |   nMAE_pct |   nRMSE_pct |   skill |   pinball_pct |   cover80_pct |   width80_pct |   crps_pct |
|:------------------------|-------:|---------------:|-----------:|------------:|--------:|--------------:|--------------:|--------------:|-----------:|
| smart_persistence       | 150544 |            100 |      3.97  |       5.645 |   0     |         1.314 |        73.639 |        10.7   |      2.927 |
| smart_persistence+cal   | 150544 |            100 |      3.97  |       5.645 |   0     |         1.231 |        80.033 |        11.304 |      2.738 |
| persistence             | 150544 |            100 |     15.859 |      20.318 |  -2.599 |         3.742 |        81.945 |        26.789 |      8.349 |
| persistence+cal         | 150544 |            100 |     15.859 |      20.318 |  -2.599 |         3.577 |        80.623 |        22.326 |      8.273 |
| empirical_quantiles     | 150544 |            100 |      5.629 |       8.529 |  -0.511 |         1.865 |        69.253 |        14.342 |      4.166 |
| empirical_quantiles+cal | 150544 |            100 |      5.629 |       8.529 |  -0.511 |         1.829 |        79.243 |        18.998 |      4.019 |
| gbm_quantile            | 150544 |            100 |      3.111 |       4.673 |   0.172 |         1.016 |        70.561 |         7.901 |      2.261 |
| gbm_quantile+cal        | 150544 |            100 |      3.111 |       4.673 |   0.172 |         0.99  |        80.051 |        10.044 |      2.191 |
| nn_quantile             | 150544 |            100 |      2.996 |       4.52  |   0.199 |         0.969 |        83.006 |         9.375 |      2.175 |
| nn_quantile+cal         | 150544 |            100 |      2.996 |       4.52  |   0.199 |         0.942 |        80.119 |         9.308 |      2.102 |

CRPS change against `smart_persistence+cal` in % (negative = better); p5-p95 from resampled weeks. A range that crosses 0 is no clear difference.

| model                   |      n |   crps_pct |   smart_persistence+cal on same rows |   change_pct |      p5 |     p95 |
|:------------------------|-------:|-----------:|-------------------------------------:|-------------:|--------:|--------:|
| nn_quantile+cal         | 150544 |      2.102 |                                2.738 |      -23.244 | -26.474 | -20.424 |
| gbm_quantile+cal        | 150544 |      2.191 |                                2.738 |      -19.983 | -23.099 | -17.028 |
| empirical_quantiles+cal | 150544 |      4.019 |                                2.738 |       46.775 |  37.092 |  56.793 |
| persistence+cal         | 150544 |      8.273 |                                2.738 |      202.11  | 177.636 | 229.355 |

Computing time for the whole walk-forward (all monthly fits, forecasts and calibration windows), seconds:

| model               |   seconds |
|:--------------------|----------:|
| smart_persistence   |       3.1 |
| persistence         |       2.8 |
| empirical_quantiles |       0   |
| gbm_quantile        |     222.5 |
| nn_quantile         |     103.9 |

nMAE % by lead time:

| lead   |    n |   empirical_quantiles |   empirical_quantiles+cal |   gbm_quantile |   gbm_quantile+cal |   nn_quantile |   nn_quantile+cal |   persistence |   persistence+cal |   smart_persistence |   smart_persistence+cal |
|:-------|-----:|----------------------:|--------------------------:|---------------:|-------------------:|--------------:|------------------:|--------------:|------------------:|--------------------:|------------------------:|
| 15 min | 9409 |                  5.63 |                      5.63 |           2.02 |               2.02 |          1.56 |              1.56 |          2.38 |              2.38 |                1.79 |                    1.79 |
| 30 min | 9409 |                  5.63 |                      5.63 |           2.28 |               2.28 |          1.96 |              1.96 |          4.58 |              4.58 |                2.24 |                    2.24 |
| 45 min | 9409 |                  5.63 |                      5.63 |           2.42 |               2.42 |          2.17 |              2.17 |          6.72 |              6.72 |                2.66 |                    2.66 |
| 1 h    | 9409 |                  5.63 |                      5.63 |           2.58 |               2.58 |          2.38 |              2.38 |          8.77 |              8.77 |                3.03 |                    3.03 |
| 1.25 h | 9409 |                  5.63 |                      5.63 |           2.75 |               2.75 |          2.58 |              2.58 |         10.72 |             10.72 |                3.36 |                    3.36 |
| 1.5 h  | 9409 |                  5.63 |                      5.63 |           2.9  |               2.9  |          2.76 |              2.76 |         12.59 |             12.59 |                3.65 |                    3.65 |
| 1.75 h | 9409 |                  5.63 |                      5.63 |           3.04 |               3.04 |          2.91 |              2.91 |         14.37 |             14.37 |                3.9  |                    3.9  |
| 2 h    | 9409 |                  5.63 |                      5.63 |           3.16 |               3.16 |          3.06 |              3.06 |         16.05 |             16.05 |                4.12 |                    4.12 |
| 2.25 h | 9409 |                  5.63 |                      5.63 |           3.28 |               3.28 |          3.19 |              3.19 |         17.64 |             17.64 |                4.32 |                    4.32 |
| 2.5 h  | 9409 |                  5.63 |                      5.63 |           3.37 |               3.37 |          3.31 |              3.31 |         19.13 |             19.13 |                4.5  |                    4.5  |
| 2.75 h | 9409 |                  5.63 |                      5.63 |           3.46 |               3.46 |          3.42 |              3.42 |         20.52 |             20.52 |                4.67 |                    4.67 |
| 3 h    | 9409 |                  5.63 |                      5.63 |           3.54 |               3.54 |          3.53 |              3.53 |         21.82 |             21.82 |                4.82 |                    4.82 |
| 3.25 h | 9409 |                  5.63 |                      5.63 |           3.62 |               3.62 |          3.63 |              3.63 |         23.03 |             23.03 |                4.95 |                    4.95 |
| 3.5 h  | 9409 |                  5.63 |                      5.63 |           3.71 |               3.71 |          3.73 |              3.73 |         24.14 |             24.14 |                5.07 |                    5.07 |
| 3.75 h | 9409 |                  5.63 |                      5.63 |           3.79 |               3.79 |          3.82 |              3.82 |         25.17 |             25.17 |                5.18 |                    5.18 |
| 4 h    | 9409 |                  5.63 |                      5.63 |           3.87 |               3.87 |          3.92 |              3.92 |         26.12 |             26.12 |                5.28 |                    5.28 |

![solar_intraday lead](solar_intraday_by_lead.png)

nMAE % by season:

| season          |      n |   empirical_quantiles |   empirical_quantiles+cal |   gbm_quantile |   gbm_quantile+cal |   nn_quantile |   nn_quantile+cal |   persistence |   persistence+cal |   smart_persistence |   smart_persistence+cal |
|:----------------|-------:|----------------------:|--------------------------:|---------------:|-------------------:|--------------:|------------------:|--------------:|------------------:|--------------------:|------------------------:|
| SW_monsoon      | 102544 |                  5.03 |                      5.03 |           2.85 |               2.85 |          2.76 |              2.76 |         15.37 |             15.37 |                3.69 |                    3.69 |
| inter_monsoon_1 |  14256 |                  6.8  |                      6.8  |           4.01 |               4.01 |          3.98 |              3.98 |         17.22 |             17.22 |                4.54 |                    4.54 |
| inter_monsoon_2 |  33744 |                  6.97 |                      6.97 |           3.53 |               3.53 |          3.3  |              3.3  |         16.76 |             16.76 |                4.59 |                    4.59 |

nMAE % by day_kind:

| day_kind   |      n |   empirical_quantiles |   empirical_quantiles+cal |   gbm_quantile |   gbm_quantile+cal |   nn_quantile |   nn_quantile+cal |   persistence |   persistence+cal |   smart_persistence |   smart_persistence+cal |
|:-----------|-------:|----------------------:|--------------------------:|---------------:|-------------------:|--------------:|------------------:|--------------:|------------------:|--------------------:|------------------------:|
| holiday    |   2816 |                  4.55 |                      4.55 |           2.48 |               2.48 |          2.53 |              2.53 |         16.83 |             16.83 |                3.8  |                    3.8  |
| poya       |   4192 |                  7.07 |                      7.07 |           4.12 |               4.12 |          3.34 |              3.34 |         14.64 |             14.64 |                4.59 |                    4.59 |
| weekend    |  38224 |                  5.43 |                      5.43 |           3.04 |               3.04 |          3    |              3    |         15.16 |             15.16 |                3.65 |                    3.65 |
| workday    | 105312 |                  5.67 |                      5.67 |           3.12 |               3.12 |          2.99 |              2.99 |         16.14 |             16.14 |                4.06 |                    4.06 |

![solar_intraday](solar_intraday_by_hour.png)

### solar — intraday: forced-curtailment days (separate group)

| model                   |     n |   coverage_pct |   nMAE_pct |   nRMSE_pct |   skill |   pinball_pct |   cover80_pct |   width80_pct |   crps_pct |
|:------------------------|------:|---------------:|-----------:|------------:|--------:|--------------:|--------------:|--------------:|-----------:|
| smart_persistence       | 16976 |            100 |      8.832 |      11.849 |   0     |         3.174 |        32.139 |        10.662 |      6.91  |
| smart_persistence+cal   | 16976 |            100 |      8.832 |      11.849 |   0     |         3.273 |        44.84  |        12.907 |      7.024 |
| persistence             | 16976 |            100 |     13.953 |      18.66  |  -0.575 |         3.475 |        82.74  |        26.057 |      7.481 |
| persistence+cal         | 16976 |            100 |     13.953 |      18.66  |  -0.575 |         3.298 |        88.407 |        23.357 |      7.128 |
| empirical_quantiles     | 16976 |            100 |     10.612 |      14.718 |  -0.242 |         3.699 |        48.256 |        14.378 |      8.064 |
| empirical_quantiles+cal | 16976 |            100 |     10.612 |      14.718 |  -0.242 |         3.224 |        62.818 |        20.449 |      7.228 |
| gbm_quantile            | 16976 |            100 |      9.213 |      12.831 |  -0.083 |         3.345 |        43.579 |        11.745 |      7.238 |
| gbm_quantile+cal        | 16976 |            100 |      9.213 |      12.831 |  -0.083 |         3.107 |        56.792 |        14.096 |      6.789 |
| nn_quantile             | 16976 |            100 |      7.907 |      11.425 |   0.036 |         3.025 |        47.155 |         9.145 |      6.44  |
| nn_quantile+cal         | 16976 |            100 |      7.907 |      11.425 |   0.036 |         2.875 |        49.252 |         9.378 |      6.122 |

nMAE % by event:

| event               |    n |   empirical_quantiles |   empirical_quantiles+cal |   gbm_quantile |   gbm_quantile+cal |   nn_quantile |   nn_quantile+cal |   persistence |   persistence+cal |   smart_persistence |   smart_persistence+cal |
|:--------------------|-----:|----------------------:|--------------------------:|---------------:|-------------------:|--------------:|------------------:|--------------:|------------------:|--------------------:|------------------------:|
| blackout_2026_10    | 4816 |                  9.37 |                      9.37 |           7.14 |               7.14 |          5.97 |              5.97 |         16.44 |             16.44 |                8.88 |                    8.88 |
| poson_2026          |  720 |                 19.48 |                     19.48 |          21.84 |              21.84 |         18.19 |             18.19 |          5.38 |              5.38 |               19.83 |                   19.83 |
| rooftop_off_2026_04 | 7184 |                 11.86 |                     11.86 |           9.66 |               9.66 |          8.53 |              8.53 |         14.29 |             14.29 |                9.21 |                    9.21 |
| rooftop_off_2026_08 | 2816 |                 10.01 |                     10.01 |           9.79 |               9.79 |          8.59 |              8.59 |         10.96 |             10.96 |                7.04 |                    7.04 |
| vesak_2026          | 1440 |                  5.27 |                      5.27 |           6.49 |               6.49 |          4.82 |              4.82 |         14.13 |             14.13 |                4.78 |                    4.78 |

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
| gbm_quantile            | 22272 |        100     |      4.224 |       6.101 |   0.245 |         1.395 |        65.971 |         9.815 |      3.11  |
| gbm_quantile+cal        | 22272 |        100     |      4.224 |       6.101 |   0.245 |         1.39  |        78.911 |        14.112 |      3.102 |
| nn_quantile             | 22272 |        100     |      4.212 |       6.04  |   0.252 |         1.342 |        77.178 |        12.449 |      3.048 |
| nn_quantile+cal         | 22272 |        100     |      4.212 |       6.04  |   0.252 |         1.353 |        79.167 |        13.686 |      3.03  |
| chronos2                | 22272 |        100     |      4.196 |       6.051 |   0.251 |         1.348 |        77.905 |        12.825 |      3.039 |
| chronos2+cal            | 22272 |        100     |      4.196 |       6.051 |   0.251 |         1.347 |        79.153 |        13.572 |      3.012 |

CRPS change against `smart_persistence+cal` in % (negative = better); p5-p95 from resampled weeks. A range that crosses 0 is no clear difference.

| model                   |     n |   crps_pct |   smart_persistence+cal on same rows |   change_pct |      p5 |     p95 |
|:------------------------|------:|-----------:|-------------------------------------:|-------------:|--------:|--------:|
| chronos2+cal            | 22272 |      3.012 |                                4.343 |      -30.631 | -35.06  | -25.809 |
| nn_quantile+cal         | 22272 |      3.03  |                                4.343 |      -30.22  | -33.623 | -26.474 |
| gbm_quantile+cal        | 22272 |      3.102 |                                4.343 |      -28.577 | -31.508 | -25.454 |
| pucsl_dayahead+cal      | 22080 |      3.989 |                                4.339 |       -8.071 | -16.216 |   0.686 |
| empirical_quantiles+cal | 22272 |      4.768 |                                4.343 |        9.801 |   1.8   |  18.139 |
| hist_avg+cal            | 22272 |      4.811 |                                4.343 |       10.793 |   2.654 |  19.21  |
| calendar_week+cal       | 22272 |      5.046 |                                4.343 |       16.197 |   8.463 |  23.875 |
| persistence+cal         | 22272 |      5.276 |                                4.343 |       21.492 |  10.072 |  32.499 |

Computing time for the whole walk-forward (all monthly fits, forecasts and calibration windows), seconds:

| model               |   seconds |
|:--------------------|----------:|
| smart_persistence   |       0.2 |
| calendar_week       |       0.2 |
| persistence         |       0.2 |
| hist_avg            |       0.2 |
| empirical_quantiles |       0   |
| pucsl_dayahead      |       0.1 |
| gbm_quantile        |     124.1 |
| nn_quantile         |      26   |
| chronos2            |      70.6 |

nMAE % by season:

| season          |     n |   calendar_week |   calendar_week+cal |   chronos2 |   chronos2+cal |   empirical_quantiles |   empirical_quantiles+cal |   gbm_quantile |   gbm_quantile+cal |   hist_avg |   hist_avg+cal |   nn_quantile |   nn_quantile+cal |   persistence |   persistence+cal |   pucsl_dayahead |   pucsl_dayahead+cal |   smart_persistence |   smart_persistence+cal |
|:----------------|------:|----------------:|--------------------:|-----------:|---------------:|----------------------:|--------------------------:|---------------:|-------------------:|-----------:|---------------:|--------------:|------------------:|--------------:|------------------:|-----------------:|---------------------:|--------------------:|------------------------:|
| SW_monsoon      | 14688 |            5.8  |                5.8  |       3.89 |           3.89 |                  6.9  |                      6.9  |           3.84 |               3.84 |       7.17 |           7.17 |          3.92 |              3.92 |          7.83 |              7.83 |             6.05 |                 6.05 |                5.25 |                    5.25 |
| inter_monsoon_1 |  2880 |           10.74 |               10.74 |       5.13 |           5.13 |                 10.31 |                     10.31 |           6.28 |               6.28 |       9.94 |           9.94 |          6.19 |              6.19 |          7.64 |              7.64 |             5.88 |                 5.88 |                7.49 |                    7.49 |
| inter_monsoon_2 |  4704 |            6.84 |                6.84 |       4.58 |           4.58 |                  6.85 |                      6.85 |           4.16 |               4.16 |       6.96 |           6.96 |          3.92 |              3.92 |          7.79 |              7.79 |             5.47 |                 5.47 |                5.79 |                    5.79 |

nMAE % by day_kind:

| day_kind   |     n |   calendar_week |   calendar_week+cal |   chronos2 |   chronos2+cal |   empirical_quantiles |   empirical_quantiles+cal |   gbm_quantile |   gbm_quantile+cal |   hist_avg |   hist_avg+cal |   nn_quantile |   nn_quantile+cal |   persistence |   persistence+cal |   pucsl_dayahead |   pucsl_dayahead+cal |   smart_persistence |   smart_persistence+cal |
|:-----------|------:|----------------:|--------------------:|-----------:|---------------:|----------------------:|--------------------------:|---------------:|-------------------:|-----------:|---------------:|--------------:|------------------:|--------------:|------------------:|-----------------:|---------------------:|--------------------:|------------------------:|
| holiday    |   672 |            8.42 |                8.42 |       7.82 |           7.82 |                 15.04 |                     15.04 |           7.39 |               7.39 |      13.5  |          13.5  |          8.91 |              8.91 |          8.66 |              8.66 |             6.49 |                 6.49 |                8.42 |                    8.42 |
| poya       |   864 |            9.06 |                9.06 |       7.43 |           7.43 |                 16.6  |                     16.6  |           7.18 |               7.18 |      14.97 |          14.97 |          6.29 |              6.29 |         16.33 |             16.33 |             5.92 |                 5.92 |                9.06 |                    9.06 |
| weekend    |  5856 |            6.17 |                6.17 |       4.73 |           4.73 |                  9.65 |                      9.65 |           4.15 |               4.15 |       8.01 |           8.01 |          4.06 |              4.06 |          8.21 |              8.21 |             5.33 |                 5.33 |                6.17 |                    6.17 |
| workday    | 14880 |            6.63 |                6.63 |       3.63 |           3.63 |                  5.53 |                      5.53 |           3.94 |               3.94 |       6.57 |           6.57 |          3.94 |              3.94 |          7.1  |              7.1  |             6.1  |                 6.1  |                5.13 |                    5.13 |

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
| gbm_quantile            | 1632 |            100 |      8.573 |      11.45  |   0.199 |         3.044 |        44.301 |        12.36  |      6.645 |
| gbm_quantile+cal        | 1632 |            100 |      8.573 |      11.45  |   0.199 |         2.809 |        63.603 |        18.612 |      6.254 |
| nn_quantile             | 1632 |            100 |      8.62  |      11.661 |   0.184 |         2.81  |        55.821 |        15.943 |      6.317 |
| nn_quantile+cal         | 1632 |            100 |      8.62  |      11.661 |   0.184 |         2.734 |        62.684 |        18.445 |      6.097 |
| chronos2                | 1632 |            100 |      7.348 |      10.501 |   0.265 |         2.461 |        65.564 |        17.072 |      5.454 |
| chronos2+cal            | 1632 |            100 |      7.348 |      10.501 |   0.265 |         2.346 |        71.63  |        18.201 |      5.235 |

nMAE % by event:

| event               |   n |   calendar_week |   calendar_week+cal |   chronos2 |   chronos2+cal |   empirical_quantiles |   empirical_quantiles+cal |   gbm_quantile |   gbm_quantile+cal |   hist_avg |   hist_avg+cal |   nn_quantile |   nn_quantile+cal |   persistence |   persistence+cal |   pucsl_dayahead |   pucsl_dayahead+cal |   smart_persistence |   smart_persistence+cal |
|:--------------------|----:|----------------:|--------------------:|-----------:|---------------:|----------------------:|--------------------------:|---------------:|-------------------:|-----------:|---------------:|--------------:|------------------:|--------------:|------------------:|-----------------:|---------------------:|--------------------:|------------------------:|
| poson_2026          |  96 |           19.34 |               19.34 |      13.33 |          13.33 |                 25.99 |                     25.99 |          12.23 |              12.23 |      24.68 |          24.68 |         11.75 |             11.75 |         21.32 |             21.32 |             3.78 |                 3.78 |               19.34 |                   19.34 |
| rooftop_off_2026_04 | 960 |           15.03 |               15.03 |       7.07 |           7.07 |                 19.64 |                     19.64 |           9.5  |               9.5  |      17.09 |          17.09 |          9.67 |              9.67 |          8.31 |              8.31 |             6.42 |                 6.42 |               10.84 |                   10.84 |
| rooftop_off_2026_08 | 384 |            7.3  |                7.3  |       4.89 |           4.89 |                 11.99 |                     11.99 |           4.18 |               4.18 |      10.35 |          10.35 |          3.87 |              3.87 |         10.1  |             10.1  |             6.45 |                 6.45 |                7.61 |                    7.61 |
| vesak_2026          | 192 |            9.18 |                9.18 |      10.68 |          10.68 |                 12.82 |                     12.82 |          10.86 |              10.86 |      10.03 |          10.03 |         11.31 |             11.31 |         15.12 |             15.12 |             4.53 |                 4.53 |                9.18 |                    9.18 |

## demand — intraday

| model                   |      n |   coverage_pct |   nMAE_pct |   nRMSE_pct |   skill |   pinball_pct |   cover80_pct |   width80_pct |   crps_pct |
|:------------------------|-------:|---------------:|-----------:|------------:|--------:|--------------:|--------------:|--------------:|-----------:|
| smart_persistence       | 356352 |            100 |      3.928 |       6.116 |   0     |         1.363 |        72.516 |         9.569 |      3.012 |
| smart_persistence+cal   | 356352 |            100 |      3.928 |       6.116 |   0     |         1.323 |        79.155 |        12.815 |      2.959 |
| persistence             | 356352 |            100 |      9.805 |      12.773 |  -1.088 |         2.624 |        73.043 |        18.434 |      5.849 |
| persistence+cal         | 356352 |            100 |      9.805 |      12.773 |  -1.088 |         2.39  |        80.487 |        16.833 |      5.423 |
| empirical_quantiles     | 356352 |            100 |      7.309 |      10.423 |  -0.704 |         2.329 |        72.346 |        21.176 |      5.281 |
| empirical_quantiles+cal | 356352 |            100 |      7.309 |      10.423 |  -0.704 |         2.16  |        77.158 |        18.764 |      4.712 |
| gbm_quantile            | 356352 |            100 |      3.168 |       4.864 |   0.205 |         1.027 |        74.525 |         8.856 |      2.311 |
| gbm_quantile+cal        | 356352 |            100 |      3.168 |       4.864 |   0.205 |         1.029 |        79.329 |        10.324 |      2.311 |
| nn_quantile             | 356352 |            100 |      2.911 |       4.392 |   0.282 |         0.936 |        78.962 |         8.859 |      2.116 |
| nn_quantile+cal         | 356352 |            100 |      2.911 |       4.392 |   0.282 |         0.938 |        78.901 |         9.243 |      2.105 |

CRPS change against `smart_persistence+cal` in % (negative = better); p5-p95 from resampled weeks. A range that crosses 0 is no clear difference.

| model                   |      n |   crps_pct |   smart_persistence+cal on same rows |   change_pct |      p5 |     p95 |
|:------------------------|-------:|-----------:|-------------------------------------:|-------------:|--------:|--------:|
| nn_quantile+cal         | 356352 |      2.105 |                                2.959 |      -28.879 | -30.682 | -26.918 |
| gbm_quantile+cal        | 356352 |      2.311 |                                2.959 |      -21.916 | -23.032 | -20.695 |
| empirical_quantiles+cal | 356352 |      4.712 |                                2.959 |       59.239 |  43.558 |  79.809 |
| persistence+cal         | 356352 |      5.423 |                                2.959 |       83.245 |  73.058 |  94.016 |

Computing time for the whole walk-forward (all monthly fits, forecasts and calibration windows), seconds:

| model               |   seconds |
|:--------------------|----------:|
| smart_persistence   |       3.1 |
| persistence         |       3   |
| empirical_quantiles |       0   |
| gbm_quantile        |     266.1 |
| nn_quantile         |     106.1 |

nMAE % by lead time:

| lead   |     n |   empirical_quantiles |   empirical_quantiles+cal |   gbm_quantile |   gbm_quantile+cal |   nn_quantile |   nn_quantile+cal |   persistence |   persistence+cal |   smart_persistence |   smart_persistence+cal |
|:-------|------:|----------------------:|--------------------------:|---------------:|-------------------:|--------------:|------------------:|--------------:|------------------:|--------------------:|------------------------:|
| 15 min | 22272 |                  7.31 |                      7.31 |           1.44 |               1.44 |          1.38 |              1.38 |          1.92 |              1.92 |                1.48 |                    1.48 |
| 30 min | 22272 |                  7.31 |                      7.31 |           1.88 |               1.88 |          1.9  |              1.9  |          3.47 |              3.47 |                2.07 |                    2.07 |
| 45 min | 22272 |                  7.31 |                      7.31 |           2.25 |               2.25 |          2.2  |              2.2  |          4.91 |              4.91 |                2.56 |                    2.56 |
| 1 h    | 22272 |                  7.31 |                      7.31 |           2.55 |               2.55 |          2.44 |              2.44 |          6.21 |              6.21 |                2.96 |                    2.96 |
| 1.25 h | 22272 |                  7.31 |                      7.31 |           2.79 |               2.79 |          2.65 |              2.65 |          7.38 |              7.38 |                3.3  |                    3.3  |
| 1.5 h  | 22272 |                  7.31 |                      7.31 |           3    |               3    |          2.81 |              2.81 |          8.41 |              8.41 |                3.6  |                    3.6  |
| 1.75 h | 22272 |                  7.31 |                      7.31 |           3.17 |               3.17 |          2.96 |              2.96 |          9.31 |              9.31 |                3.87 |                    3.87 |
| 2 h    | 22272 |                  7.31 |                      7.31 |           3.31 |               3.31 |          3.07 |              3.07 |         10.09 |             10.09 |                4.09 |                    4.09 |
| 2.25 h | 22272 |                  7.31 |                      7.31 |           3.44 |               3.44 |          3.16 |              3.16 |         10.79 |             10.79 |                4.29 |                    4.29 |
| 2.5 h  | 22272 |                  7.31 |                      7.31 |           3.54 |               3.54 |          3.24 |              3.24 |         11.46 |             11.46 |                4.48 |                    4.48 |
| 2.75 h | 22272 |                  7.31 |                      7.31 |           3.64 |               3.64 |          3.31 |              3.31 |         12.12 |             12.12 |                4.65 |                    4.65 |
| 3 h    | 22272 |                  7.31 |                      7.31 |           3.73 |               3.73 |          3.37 |              3.37 |         12.8  |             12.8  |                4.8  |                    4.8  |
| 3.25 h | 22272 |                  7.31 |                      7.31 |           3.83 |               3.83 |          3.43 |              3.43 |         13.49 |             13.49 |                4.95 |                    4.95 |
| 3.5 h  | 22272 |                  7.31 |                      7.31 |           3.93 |               3.93 |          3.49 |              3.49 |         14.17 |             14.17 |                5.11 |                    5.11 |
| 3.75 h | 22272 |                  7.31 |                      7.31 |           4.04 |               4.04 |          3.56 |              3.56 |         14.84 |             14.84 |                5.25 |                    5.25 |
| 4 h    | 22272 |                  7.31 |                      7.31 |           4.14 |               4.14 |          3.62 |              3.62 |         15.5  |             15.5  |                5.38 |                    5.38 |

![demand_intraday lead](demand_intraday_by_lead.png)

nMAE % by season:

| season          |      n |   empirical_quantiles |   empirical_quantiles+cal |   gbm_quantile |   gbm_quantile+cal |   nn_quantile |   nn_quantile+cal |   persistence |   persistence+cal |   smart_persistence |   smart_persistence+cal |
|:----------------|-------:|----------------------:|--------------------------:|---------------:|-------------------:|--------------:|------------------:|--------------:|------------------:|--------------------:|------------------------:|
| SW_monsoon      | 235008 |                  6.88 |                      6.88 |           2.94 |               2.94 |          2.7  |              2.7  |          9.49 |              9.49 |                3.69 |                    3.69 |
| inter_monsoon_1 |  46080 |                 10.26 |                     10.26 |           3.87 |               3.87 |          3.65 |              3.65 |          9.37 |              9.37 |                4.47 |                    4.47 |
| inter_monsoon_2 |  75264 |                  6.84 |                      6.84 |           3.44 |               3.44 |          3.12 |              3.12 |         11.05 |             11.05 |                4.34 |                    4.34 |

nMAE % by day_kind:

| day_kind   |      n |   empirical_quantiles |   empirical_quantiles+cal |   gbm_quantile |   gbm_quantile+cal |   nn_quantile |   nn_quantile+cal |   persistence |   persistence+cal |   smart_persistence |   smart_persistence+cal |
|:-----------|-------:|----------------------:|--------------------------:|---------------:|-------------------:|--------------:|------------------:|--------------:|------------------:|--------------------:|------------------------:|
| holiday    |  10752 |                 14.99 |                     14.99 |           4.04 |               4.04 |          4.07 |              4.07 |          9.09 |              9.09 |                4.53 |                    4.53 |
| poya       |  13824 |                 16.64 |                     16.64 |           3.95 |               3.95 |          3.7  |              3.7  |          8.26 |              8.26 |                4.69 |                    4.69 |
| weekend    |  93696 |                  9.62 |                      9.62 |           3.21 |               3.21 |          2.88 |              2.88 |          9.14 |              9.14 |                3.94 |                    3.94 |
| workday    | 238080 |                  5.51 |                      5.51 |           3.07 |               3.07 |          2.83 |              2.83 |         10.19 |             10.19 |                3.85 |                    3.85 |

![demand_intraday](demand_intraday_by_hour.png)

### demand — intraday: forced-curtailment days (separate group)

| model                   |     n |   coverage_pct |   nMAE_pct |   nRMSE_pct |   skill |   pinball_pct |   cover80_pct |   width80_pct |   crps_pct |
|:------------------------|------:|---------------:|-----------:|------------:|--------:|--------------:|--------------:|--------------:|-----------:|
| smart_persistence       | 26112 |            100 |      4.799 |       7.054 |   0     |         1.711 |        62.316 |         9.339 |      3.741 |
| smart_persistence+cal   | 26112 |            100 |      4.799 |       7.054 |   0     |         1.627 |        70.439 |        12.744 |      3.624 |
| persistence             | 26112 |            100 |      8.356 |      10.795 |  -0.53  |         2.366 |        72.729 |        18.224 |      5.118 |
| persistence+cal         | 26112 |            100 |      8.356 |      10.795 |  -0.53  |         2.128 |        81.775 |        16.086 |      4.634 |
| empirical_quantiles     | 26112 |            100 |     17.35  |      22.022 |  -2.122 |         5.529 |        54.228 |        23.68  |     12.049 |
| empirical_quantiles+cal | 26112 |            100 |     17.35  |      22.022 |  -2.122 |         5.432 |        50.368 |        24.957 |     11.702 |
| gbm_quantile            | 26112 |            100 |      4.143 |       6.047 |   0.143 |         1.353 |        67.387 |         9.709 |      3.032 |
| gbm_quantile+cal        | 26112 |            100 |      4.143 |       6.047 |   0.143 |         1.346 |        73.851 |        11.812 |      3.03  |
| nn_quantile             | 26112 |            100 |      4.235 |       6.147 |   0.129 |         1.382 |        69.826 |        10.568 |      3.111 |
| nn_quantile+cal         | 26112 |            100 |      4.235 |       6.147 |   0.129 |         1.398 |        67.536 |        10.677 |      3.131 |

nMAE % by event:

| event               |     n |   empirical_quantiles |   empirical_quantiles+cal |   gbm_quantile |   gbm_quantile+cal |   nn_quantile |   nn_quantile+cal |   persistence |   persistence+cal |   smart_persistence |   smart_persistence+cal |
|:--------------------|------:|----------------------:|--------------------------:|---------------:|-------------------:|--------------:|------------------:|--------------:|------------------:|--------------------:|------------------------:|
| poson_2026          |  1536 |                 25.99 |                     25.99 |           5.35 |               5.35 |          4.69 |              4.69 |          7.56 |              7.56 |                6.31 |                    6.31 |
| rooftop_off_2026_04 | 15360 |                 19.53 |                     19.53 |           4.24 |               4.24 |          4.57 |              4.57 |          8.42 |              8.42 |                4.69 |                    4.69 |
| rooftop_off_2026_08 |  6144 |                 11.99 |                     11.99 |           3.76 |               3.76 |          3.46 |              3.46 |          8.2  |              8.2  |                4.88 |                    4.88 |
| vesak_2026          |  3072 |                 12.84 |                     12.84 |           3.81 |               3.81 |          3.89 |              3.89 |          8.74 |              8.74 |                4.4  |                    4.4  |

## Calibration

Conformal (CQR, each tail separately), per local hour (intraday: per hour and lead band; demand: workdays and rest days apart), recalibrated every issue day on the last 60 days of out-of-sample errors. With adaptive conformal (step 0.1) the tail levels actually used move with recent misses, except misses on curtailment days; `aci_tail_lo/hi` is their mean (nominal 0.1 each).

`calib_cal` = P10-P90 coverage % on the calibration window at the nominal levels (acceptance: 80 +/- 3), mean and min/max over all updates. `calib_raw` = before calibration. **Test coverage** (the honest number) is `cover80_pct` of the `+cal` rows in the tables above. Intraday persistence can stay above 80 %: its errors are one-sided at long leads, and a range must contain its own P50.

| target   | mode      | model                          |   updates |   n_calib_mean |   calib_raw |   calib_cal |   calib_cal_min |   calib_cal_max |   aci_tail_lo |   aci_tail_hi |
|:---------|:----------|:-------------------------------|----------:|---------------:|------------:|------------:|----------------:|----------------:|--------------:|--------------:|
| solar    | day_ahead | chronos2                       |       239 |        2388.75 |      81.957 |      81.34  |          80.984 |          82.002 |         0.084 |         0.093 |
| solar    | day_ahead | empirical_quantiles            |       239 |        2388.75 |      68.288 |      81.35  |          80.984 |          82.002 |         0.105 |         0.13  |
| solar    | day_ahead | gbm_quantile                   |       239 |        2388.75 |      61.456 |      81.717 |          80.984 |          83.19  |         0.098 |         0.109 |
| solar    | day_ahead | hist_avg                       |       239 |        2388.75 |      82.494 |      81.345 |          80.984 |          82.06  |         0.113 |         0.123 |
| solar    | day_ahead | nn_quantile                    |       239 |        2388.75 |      82.821 |      81.767 |          81.214 |          82.839 |         0.095 |         0.106 |
| solar    | day_ahead | nwp_physical                   |       239 |        2388.75 |      67.539 |      83.604 |          82.038 |          86.651 |         0.119 |         0.234 |
| solar    | day_ahead | persistence                    |       239 |        2388.75 |      77.307 |      81.356 |          80.984 |          82.006 |         0.082 |         0.092 |
| solar    | day_ahead | pucsl_dayahead                 |       239 |        2366.41 |      72.747 |      83.422 |          81.253 |          86.933 |         0.198 |         0.124 |
| solar    | day_ahead | smart_persistence              |       239 |        2388.75 |      75.413 |      81.751 |          80.898 |          82.548 |         0.085 |         0.088 |
| solar    | intraday  | empirical_quantiles            |       240 |       38231.3  |      68.103 |      80.761 |          80.436 |          81.11  |         0.101 |         0.127 |
| solar    | intraday  | gbm_quantile                   |       240 |       38231.3  |      69.895 |      80.548 |          80.272 |          81.241 |         0.088 |         0.106 |
| solar    | intraday  | nn_quantile                    |       240 |       38231.3  |      83.208 |      80.586 |          80.275 |          81.06  |         0.093 |         0.093 |
| solar    | intraday  | persistence                    |       240 |       38231.3  |      82.029 |      87.608 |          86.236 |          88.526 |         0.166 |         0.141 |
| solar    | intraday  | smart_persistence              |       240 |       38231.3  |      74.198 |      81.018 |          80.658 |          81.621 |         0.091 |         0.095 |
| demand   | day_ahead | calendar_week (rest day)       |        79 |        1820.66 |      74.798 |      83.821 |          82.5   |          85.863 |         0.091 |         0.107 |
| demand   | day_ahead | calendar_week (workday)        |       160 |        3754.5  |      76.749 |      81.875 |          81.25  |          82.517 |         0.107 |         0.1   |
| demand   | day_ahead | chronos2 (rest day)            |        79 |        1820.66 |      73.12  |      83.823 |          82.552 |          86.012 |         0.125 |         0.091 |
| demand   | day_ahead | chronos2 (workday)             |       160 |        3754.5  |      80.089 |      81.795 |          81.25  |          82.461 |         0.088 |         0.1   |
| demand   | day_ahead | empirical_quantiles (rest day) |        79 |        1820.66 |      69.454 |      85.904 |          83.073 |          88     |         0.128 |         0.128 |
| demand   | day_ahead | empirical_quantiles (workday)  |       160 |        3754.5  |      71.412 |      82.004 |          81.25  |          84.375 |         0.105 |         0.11  |
| demand   | day_ahead | gbm_quantile (rest day)        |        79 |        1820.66 |      64.379 |      83.745 |          82.5   |          85.789 |         0.097 |         0.114 |
| demand   | day_ahead | gbm_quantile (workday)         |       160 |        3754.5  |      66.393 |      81.808 |          81.25  |          82.545 |         0.097 |         0.095 |
| demand   | day_ahead | hist_avg (rest day)            |        79 |        1820.66 |      73.571 |      84.347 |          82.656 |          86.83  |         0.139 |         0.109 |
| demand   | day_ahead | hist_avg (workday)             |       160 |        3754.5  |      78.225 |      82.116 |          81.25  |          85.079 |         0.12  |         0.102 |
| demand   | day_ahead | nn_quantile (rest day)         |        79 |        1820.66 |      80.242 |      83.78  |          82.5   |          85.714 |         0.106 |         0.103 |
| demand   | day_ahead | nn_quantile (workday)          |       160 |        3754.5  |      76.577 |      81.796 |          81.25  |          82.432 |         0.103 |         0.091 |
| demand   | day_ahead | persistence (rest day)         |        79 |        1820.66 |      70.835 |      85.401 |          82.604 |          89.069 |         0.11  |         0.167 |
| demand   | day_ahead | persistence (workday)          |       160 |        3754.5  |      80.595 |      81.881 |          81.25  |          82.658 |         0.09  |         0.08  |
| demand   | day_ahead | pucsl_dayahead (rest day)      |        79 |        1800.3  |      75.684 |      83.965 |          82.5   |          85.714 |         0.105 |         0.11  |
| demand   | day_ahead | pucsl_dayahead (workday)       |       160 |        3729.3  |      73.715 |      81.985 |          81.25  |          82.933 |         0.099 |         0.103 |
| demand   | day_ahead | smart_persistence (rest day)   |        79 |        1820.66 |      67.625 |      83.807 |          82.5   |          85.863 |         0.091 |         0.109 |
| demand   | day_ahead | smart_persistence (workday)    |       160 |        3754.5  |      78.994 |      81.882 |          81.25  |          82.686 |         0.094 |         0.091 |
| demand   | intraday  | empirical_quantiles (rest day) |       118 |       29079.9  |      69.581 |      84.477 |          81.448 |          86.95  |         0.11  |         0.14  |
| demand   | intraday  | empirical_quantiles (workday)  |       199 |       60241    |      71.443 |      81.186 |          80.488 |          83.895 |         0.106 |         0.108 |
| demand   | intraday  | gbm_quantile (rest day)        |       118 |       29079.9  |      73.276 |      80.739 |          80.469 |          81.036 |         0.097 |         0.097 |
| demand   | intraday  | gbm_quantile (workday)         |       199 |       60241    |      75.489 |      80.323 |          80.234 |          80.434 |         0.098 |         0.096 |
| demand   | intraday  | nn_quantile (rest day)         |       118 |       29079.9  |      80.719 |      80.747 |          80.469 |          81.124 |         0.101 |         0.098 |
| demand   | intraday  | nn_quantile (workday)          |       199 |       60241    |      78.801 |      80.323 |          80.234 |          80.428 |         0.095 |         0.095 |
| demand   | intraday  | persistence (rest day)         |       118 |       29079.9  |      74.013 |      84.809 |          84.368 |          85.527 |         0.113 |         0.126 |
| demand   | intraday  | persistence (workday)          |       199 |       60241    |      73.348 |      84.727 |          84.349 |          85.227 |         0.112 |         0.128 |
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

Forecasts used: day_ahead: solar `chronos2+cal`, demand `nn_quantile+cal`; intraday: solar `nn_quantile+cal`, demand `nn_quantile+cal`

must_run and error dependence per test month (day-ahead):

| month   |   must_run_mw |   rho |   phi_solar |   phi_demand |
|:--------|--------------:|------:|------------:|-------------:|
| 2026-04 |        745    | 0.245 |       0.956 |        0.948 |
| 2026-05 |        863    | 0.31  |       0.961 |        0.967 |
| 2026-06 |        828.35 | 0.266 |       0.957 |        0.97  |
| 2026-07 |        821    | 0.331 |       0.946 |        0.951 |
| 2026-08 |        810.7  | 0.415 |       0.935 |        0.928 |
| 2026-09 |        816.7  | 0.382 |       0.949 |        0.923 |
| 2026-10 |        787.5  | 0.434 |       0.954 |        0.93  |
| 2026-11 |        831.15 | 0.481 |       0.956 |        0.932 |

**Do the day paths behave like real days?** If slots were independent, errors would cancel over the day and the daily total would look far too certain. Share of normal days whose actual total falls inside the P10-P90 of the path totals (target 80 %):

| daily total   | draws             |   days |   inside_p10_p90_pct |   mean_width_mwh |
|:--------------|:------------------|-------:|---------------------:|-----------------:|
| solar         | AR(1) paths       |    213 |               74.648 |         3332.01  |
| solar         | independent slots |    213 |               21.596 |          701.884 |
| demand        | AR(1) paths       |    213 |               78.404 |         4323.31  |
| demand        | independent slots |    213 |               21.127 |          809.754 |

### Range width and coverage of the forecasts that feed the surplus

Normal test days. Width = mean P90 - P10, % of installed capacity (solar) or of mean demand (demand). Coverage target 80 %.

By day type:

| day type   |   demand day_ahead: cover |   demand day_ahead: width |   demand intraday: cover |   demand intraday: width |   solar day_ahead: cover |   solar day_ahead: width |   solar intraday: cover |   solar intraday: width |
|:-----------|--------------------------:|--------------------------:|-------------------------:|-------------------------:|-------------------------:|-------------------------:|------------------------:|------------------------:|
| holiday    |                      72.3 |                      22.6 |                     72   |                     11.2 |                     89.8 |                     17.4 |                    81.6 |                     8.9 |
| poya       |                      73.5 |                      17.6 |                     74.8 |                     10.3 |                     69.8 |                     15.1 |                    74.8 |                     9.6 |
| weekend    |                      78.2 |                      13.4 |                     79.1 |                      9.3 |                     74.6 |                     13.6 |                    79.8 |                     9   |
| workday    |                      80.2 |                      13.2 |                     79.4 |                      9.1 |                     81.6 |                     14   |                    80.4 |                     9.4 |

By intraday lead band:

| intraday lead band   |   demand intraday: cover |   demand intraday: width |   solar intraday: cover |   solar intraday: width |
|:---------------------|-------------------------:|-------------------------:|------------------------:|------------------------:|
| 0-1 h                |                     79.5 |                      6.4 |                    80.6 |                     6.4 |
| 1-2 h                |                     79   |                      9.1 |                    80.1 |                     8.9 |
| 2-4 h                |                     78.5 |                     10.7 |                    79.9 |                    11   |

By local hour:

|   local hour |   demand day_ahead: cover |   demand day_ahead: width |   demand intraday: cover |   demand intraday: width |   solar day_ahead: cover |   solar day_ahead: width |   solar intraday: cover |   solar intraday: width |
|-------------:|--------------------------:|--------------------------:|-------------------------:|-------------------------:|-------------------------:|-------------------------:|------------------------:|------------------------:|
|            0 |                      78.6 |                       7.3 |                     78.2 |                      5.7 |                    nan   |                    nan   |                   nan   |                   nan   |
|            1 |                      80   |                       6.9 |                     79.6 |                      5.2 |                    nan   |                    nan   |                   nan   |                   nan   |
|            2 |                      80.6 |                       6.7 |                     79.2 |                      4.4 |                    nan   |                    nan   |                   nan   |                   nan   |
|            3 |                      79.5 |                       6.5 |                     79.3 |                      3.5 |                    nan   |                    nan   |                   nan   |                   nan   |
|            4 |                      80.5 |                       6.8 |                     79.7 |                      3.5 |                    nan   |                    nan   |                   nan   |                   nan   |
|            5 |                      81.1 |                       9.1 |                     80.7 |                      5.3 |                    nan   |                    nan   |                   nan   |                   nan   |
|            6 |                      80.5 |                       9.3 |                     79.8 |                      5.9 |                     86.1 |                      2.2 |                    87.6 |                     2.6 |
|            7 |                      77.7 |                      10.5 |                     79   |                      9.3 |                     79.1 |                      7.3 |                    80.2 |                     6.4 |
|            8 |                      77.4 |                      14.7 |                     77.9 |                     12.2 |                     81.5 |                     12.6 |                    78.6 |                    10.4 |
|            9 |                      80.9 |                      18.9 |                     78.7 |                     14.9 |                     79.3 |                     17.3 |                    78.7 |                    12.4 |
|           10 |                      77.4 |                      20.8 |                     79.4 |                     16.1 |                     78.1 |                     19.3 |                    79.7 |                    13.4 |
|           11 |                      78.4 |                      23.4 |                     78.9 |                     17   |                     79.1 |                     21.1 |                    79.8 |                    12.6 |
|           12 |                      78.8 |                      24.6 |                     78.6 |                     16.3 |                     79.6 |                     20.8 |                    80.2 |                    11.1 |
|           13 |                      81   |                      23.3 |                     79.5 |                     15.6 |                     79.8 |                     18.6 |                    80.9 |                    10.6 |
|           14 |                      80.8 |                      21.7 |                     80   |                     15.1 |                     79.9 |                     15.5 |                    80   |                     9.7 |
|           15 |                      79.7 |                      20   |                     80.3 |                     13.7 |                     77.2 |                     11.4 |                    79.8 |                     8.2 |
|           16 |                      81.5 |                      16.6 |                     80.1 |                     11.6 |                     79   |                      7.3 |                    79.7 |                     5.1 |
|           17 |                      78.3 |                      13.2 |                     77.6 |                      9.5 |                     81.2 |                      3.9 |                    80.7 |                     2.8 |
|           18 |                      76.3 |                      12   |                     77.8 |                      8.8 |                    nan   |                    nan   |                   nan   |                   nan   |
|           19 |                      75.3 |                      12.4 |                     76.8 |                      8.2 |                    nan   |                    nan   |                   nan   |                   nan   |
|           20 |                      78.2 |                      11.7 |                     77.1 |                      6.3 |                    nan   |                    nan   |                   nan   |                   nan   |
|           21 |                      78.1 |                      11.5 |                     77.7 |                      5.3 |                    nan   |                    nan   |                   nan   |                   nan   |
|           22 |                      80.2 |                      10.8 |                     78.4 |                      4.5 |                    nan   |                    nan   |                   nan   |                   nan   |
|           23 |                      79.1 |                       9.9 |                     79.2 |                      3.9 |                    nan   |                    nan   |                   nan   |                   nan   |

### Scores (daytime slots)

| mode      | group                  |      n |   observed_pos_pct |   observed_raw_pos_pct |   flag_slots_pct |   mean_prob |   brier |   violation_pct |   mean_exceed_mw |   mean_required_mw_when_cut |
|:----------|:-----------------------|-------:|-------------------:|-----------------------:|-----------------:|------------:|--------:|----------------:|-----------------:|----------------------------:|
| day_ahead | normal days            |   9409 |              9.81  |                  5.93  |           26.209 |       0.112 |   0.054 |           2.561 |          104.889 |                     236.715 |
| day_ahead | cut days (no blackout) |    760 |             50.921 |                 20.658 |           57.105 |       0.323 |   0.171 |          22.895 |          202.704 |                     467.616 |
| intraday  | normal days            | 150544 |              9.81  |                  5.93  |           17.557 |       0.084 |   0.051 |           4.427 |          102.989 |                     166.874 |
| intraday  | cut days (no blackout) |  12160 |             50.921 |                 20.658 |           53.141 |       0.395 |   0.106 |          30.115 |          151.578 |                     354.552 |

### Do the remaining scope.md §8 proposals hold?

Day-ahead, normal test days. Tolerances were set before looking at the result.

| proposal             | check                                                  |   value | target                         | holds   |
|:---------------------|:-------------------------------------------------------|--------:|:-------------------------------|:--------|
| tails (split normal) | solar: inside P25-P75, %                               |  53.916 | 50 +/- 5                       | yes     |
| tails (split normal) | solar: inside P5-P95, %                                |  88.341 | 90 +/- 3                       | yes     |
| tails (split normal) | solar: inside P2-P98, %                                |  93.612 | 96 +/- 3                       | yes     |
| tails (split normal) | demand: inside P25-P75, %                              |  51.643 | 50 +/- 5                       | yes     |
| tails (split normal) | demand: inside P5-P95, %                               |  87.913 | 90 +/- 3                       | yes     |
| tails (split normal) | demand: inside P2-P98, %                               |  93.341 | 96 +/- 3                       | yes     |
| 1000 scenarios       | required_mw vs 5000 draws, mean gap, MW                |  11.585 | <= 25                          | yes     |
| 1000 scenarios       | watch: same answer as 5000 draws, % of days            |  98.745 | >= 95                          | yes     |
| 1000 scenarios       | cut_likely: same answer as 5000 draws, % of days       |  99.582 | >= 95                          | yes     |
| copula link          | solar - demand inside P10-P90 (daylight), with link, % |  86.077 | 80 +/- 3                       | NO      |
| copula link          | the same without the link, %                           |  91.784 | further from 80 than with link | yes     |

### Would C1 have flagged the cuts? (day-ahead, issued 18:00 the day before)

**Known events (main yardstick).** Blackout / unusable days are left out.

| level      | rule            | cut days hit   |   hit % |   events hit | normal days flagged   |   false alarm % |
|:-----------|:----------------|:---------------|--------:|-------------:|:----------------------|----------------:|
| watch      | required_mw > 0 | 16 of 17       |  94.118 |            4 | 139 of 213            |          65.258 |
| cut likely | P50 surplus > 0 | 13 of 17       |  76.471 |            4 | 45 of 213             |          21.127 |

By event (days reaching each level):

| event               |   days |   watch |   cut_likely | blackout   |   observed_flag |   max_prob |   peak_required_mw |
|:--------------------|-------:|--------:|-------------:|:-----------|----------------:|-----------:|-------------------:|
| rooftop_off_2025_04 |      9 |       9 |            2 | True       |               5 |      0.813 |            828.418 |
| rooftop_off_2026_04 |     10 |       9 |            6 | False      |               9 |      0.99  |            905.186 |
| vesak_2026          |      2 |       2 |            2 | False      |               2 |      0.949 |           1415.06  |
| poson_2026          |      1 |       1 |            1 | False      |               1 |      0.845 |            589.717 |
| rooftop_off_2026_08 |      4 |       4 |            4 | False      |               4 |      0.962 |            790.415 |
| blackout_2026_10    |      7 |       3 |            1 | True       |               1 |      0.994 |           1423.09  |

**Sensitivity: other day-ahead solar forecasts** (the one used was chosen on Oct 2025 - Mar 2026, see `calibration_select`):

| day-ahead solar   |   solar CRPS % |   watch hit % |   watch false % |   cut likely hit % |   cut likely false % |
|:------------------|---------------:|--------------:|----------------:|-------------------:|---------------------:|
| chronos2 (used)   |          2.915 |        94.118 |          65.258 |             76.471 |               21.127 |
| nwp_physical      |          3.603 |        94.118 |          73.709 |             82.353 |               26.291 |
| gbm_quantile      |          3.008 |        94.118 |          66.667 |             70.588 |               24.413 |
| nn_quantile       |          2.999 |        94.118 |          61.033 |             70.588 |               22.066 |

**Observed surplus (secondary).** Same two-slot rule on the rebuilt surplus: 34 % of normal days and 94 % of cut days (without the rooftop add-back: 18 % and 53 %).

**Threshold sweep**, one setting changed at a time (test window, blackout days left out). For information only: the two levels are fixed by definition and must not be picked from this table, which is the test set.

| changed           |   risk |   min_mw |   min_slots |   cut_days_hit |   cut_days |   hit_pct |   events_hit |   events |   false_alarm_pct |   normal_days |
|:------------------|-------:|---------:|------------:|---------------:|-----------:|----------:|-------------:|---------:|------------------:|--------------:|
| risk level        |   0.5  |        0 |           2 |             13 |         17 |    76.471 |            4 |        4 |            21.127 |           213 |
| risk level        |   0.6  |        0 |           2 |             13 |         17 |    76.471 |            4 |        4 |            24.883 |           213 |
| risk level        |   0.7  |        0 |           2 |             15 |         17 |    88.235 |            4 |        4 |            35.211 |           213 |
| risk level        |   0.8  |        0 |           2 |             15 |         17 |    88.235 |            4 |        4 |            47.887 |           213 |
| risk level        |   0.9  |        0 |           2 |             16 |         17 |    94.118 |            4 |        4 |            65.258 |           213 |
| risk level        |   0.95 |        0 |           2 |             16 |         17 |    94.118 |            4 |        4 |            74.178 |           213 |
| smallest cut, MW  |   0.9  |      100 |           2 |             15 |         17 |    88.235 |            4 |        4 |            46.479 |           213 |
| smallest cut, MW  |   0.9  |      200 |           2 |             14 |         17 |    82.353 |            4 |        4 |            31.925 |           213 |
| smallest cut, MW  |   0.9  |      300 |           2 |             13 |         17 |    76.471 |            4 |        4 |            24.413 |           213 |
| smallest cut, MW  |   0.9  |      500 |           2 |             11 |         17 |    64.706 |            4 |        4 |            10.798 |           213 |
| consecutive slots |   0.9  |        0 |           1 |             16 |         17 |    94.118 |            4 |        4 |            67.606 |           213 |
| consecutive slots |   0.9  |        0 |           4 |             15 |         17 |    88.235 |            4 |        4 |            62.441 |           213 |
| consecutive slots |   0.9  |        0 |           8 |             15 |         17 |    88.235 |            4 |        4 |            56.338 |           213 |

Day by day:

| date_local   | event               | outage   | watch   | cut_likely   |   max_prob |   peak_required_mw |   required_mwh |   peak_observed_mw | observed_flag   |
|:-------------|:--------------------|:---------|:--------|:-------------|-----------:|-------------------:|---------------:|-------------------:|:----------------|
| 2025-04-13   | rooftop_off_2025_04 | True     | True    | True         |      0.813 |            828.418 |       5159.21  |            155     | True            |
| 2025-04-14   | rooftop_off_2025_04 | True     | True    | False        |      0.47  |            448.727 |       2259.62  |            164     | True            |
| 2025-04-15   | rooftop_off_2025_04 | True     | True    | False        |      0.279 |            350.215 |        997.545 |            188     | True            |
| 2025-04-16   | rooftop_off_2025_04 | True     | True    | False        |      0.268 |            302.453 |        819.337 |            125     | True            |
| 2025-04-17   | rooftop_off_2025_04 | True     | True    | False        |      0.263 |            343.803 |        833.882 |            -95     | False           |
| 2025-04-18   | rooftop_off_2025_04 | True     | True    | False        |      0.466 |            502.775 |       2525.68  |            -93     | False           |
| 2025-04-19   | rooftop_off_2025_04 | True     | True    | False        |      0.252 |            212.547 |        806.54  |            -70     | False           |
| 2025-04-20   | rooftop_off_2025_04 | True     | True    | True         |      0.514 |            563.461 |       2895.45  |             18     | True            |
| 2025-04-21   | rooftop_off_2025_04 | True     | True    | False        |      0.117 |             53.769 |         27.832 |           -368     | False           |
| 2026-04-10   | rooftop_off_2026_04 | False    | False   | False        |      0.03  |              0     |          0     |           -128     | False           |
| 2026-04-11   | rooftop_off_2026_04 | False    | True    | False        |      0.18  |             72.306 |         37.911 |             48.093 | True            |
| 2026-04-12   | rooftop_off_2026_04 | False    | True    | False        |      0.407 |            271.368 |        823.032 |            725.969 | True            |
| 2026-04-13   | rooftop_off_2026_04 | False    | True    | True         |      0.668 |            575.194 |       2580.26  |            448.566 | True            |
| 2026-04-14   | rooftop_off_2026_04 | False    | True    | True         |      0.896 |            905.186 |       4493.21  |            784.853 | True            |
| 2026-04-15   | rooftop_off_2026_04 | False    | True    | False        |      0.352 |            182.673 |        329.39  |            712.478 | True            |
| 2026-04-16   | rooftop_off_2026_04 | False    | True    | True         |      0.619 |            899.361 |       5006.4   |            798.312 | True            |
| 2026-04-17   | rooftop_off_2026_04 | False    | True    | True         |      0.704 |            861.721 |       4278.06  |            488.274 | True            |
| 2026-04-18   | rooftop_off_2026_04 | False    | True    | True         |      0.855 |            603.386 |       2740.92  |            102     | True            |
| 2026-04-19   | rooftop_off_2026_04 | False    | True    | True         |      0.99  |            904.008 |       5010.88  |            179     | True            |
| 2026-05-01   | vesak_2026          | False    | True    | True         |      0.751 |            657.237 |       3789.88  |            592.449 | True            |
| 2026-05-02   | vesak_2026          | False    | True    | True         |      0.949 |           1415.06  |       9455.78  |            380.958 | True            |
| 2026-06-29   | poson_2026          | False    | True    | True         |      0.845 |            589.717 |       2725.8   |            654.695 | True            |
| 2026-08-27   | rooftop_off_2026_08 | False    | True    | True         |      0.952 |            769.466 |       3385.53  |            634.88  | True            |
| 2026-08-28   | rooftop_off_2026_08 | False    | True    | True         |      0.533 |            352.962 |       1119.09  |            283.371 | True            |
| 2026-08-29   | rooftop_off_2026_08 | False    | True    | True         |      0.65  |            379.949 |       1324.86  |            490.935 | True            |
| 2026-08-30   | rooftop_off_2026_08 | False    | True    | True         |      0.962 |            790.415 |       3635.36  |            768.913 | True            |
| 2026-10-17   | blackout_2026_10    | True     | True    | False        |      0.365 |            259.473 |        708.451 |           2431.64  | True            |
| 2026-10-18   | blackout_2026_10    | True     | True    | True         |      0.994 |           1423.09  |       7028.09  |            -92.5   | False           |
| 2026-10-19   | blackout_2026_10    | True     | True    | False        |      0.152 |             70.285 |         61.283 |           -371.5   | False           |
| 2026-10-20   | blackout_2026_10    | True     | False   | False        |      0.086 |              0     |          0     |           -247.5   | False           |
| 2026-10-21   | blackout_2026_10    | True     | False   | False        |      0.061 |              0     |          0     |           -282.5   | False           |
| 2026-10-22   | blackout_2026_10    | True     | False   | False        |      0.008 |              0     |          0     |           -624.5   | False           |
| 2026-10-23   | blackout_2026_10    | True     | False   | False        |      0.108 |             17.711 |          6.767 |           -315.5   | False           |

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

