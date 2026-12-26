# C1 calibration choices, 2025-10-01 to 2026-03-31

Pre-test window only. `gap` = mean distance of P10-P90 coverage from 80 points; `worst_month_gap` = largest monthly distance.

## By adaptive step (mean over models, targets, modes)

|   aci_gamma |   gap |   worst_month_gap |   width80_pct |   crps_pct |
|------------:|------:|------------------:|--------------:|-----------:|
|        0    | 1.825 |            14.084 |        18.097 |      4.29  |
|        0.02 | 0.636 |            13.123 |        19.601 |      4.315 |
|        0.05 | 0.721 |            10.874 |        19.861 |      4.296 |
|        0.1  | 0.525 |             7.99  |        18.655 |      4.198 |

## Detail

| target   | mode      | model                   |   aci_gamma |   cover80_pct |   worst_month_gap |   width80_pct |   nMAE_pct |   crps_pct |
|:---------|:----------|:------------------------|------------:|--------------:|------------------:|--------------:|-----------:|-----------:|
| demand   | day_ahead | calendar_week+cal       |        0    |        77.607 |            23.985 |        22.397 |      6.701 |      5.302 |
| demand   | day_ahead | calendar_week+cal       |        0.02 |        80.001 |            21.599 |        26.111 |      6.701 |      5.435 |
| demand   | day_ahead | calendar_week+cal       |        0.05 |        80.203 |            16.66  |        27.467 |      6.701 |      5.482 |
| demand   | day_ahead | calendar_week+cal       |        0.1  |        78.511 |            13.669 |        24.367 |      6.701 |      5.266 |
| demand   | day_ahead | hist_avg+cal            |        0    |        77.331 |            11.667 |        19.303 |      7.889 |      5.129 |
| demand   | day_ahead | hist_avg+cal            |        0.02 |        80.122 |            13.716 |        20.818 |      7.889 |      5.143 |
| demand   | day_ahead | hist_avg+cal            |        0.05 |        81.072 |            11.835 |        21.694 |      7.889 |      5.155 |
| demand   | day_ahead | hist_avg+cal            |        0.1  |        80.588 |             8.757 |        20.179 |      7.889 |      5.023 |
| demand   | day_ahead | smart_persistence+cal   |        0    |        78.125 |            11.317 |        18.854 |      5.567 |      4.424 |
| demand   | day_ahead | smart_persistence+cal   |        0.02 |        79.713 |            11.095 |        20.874 |      5.567 |      4.524 |
| demand   | day_ahead | smart_persistence+cal   |        0.05 |        80.312 |            10.961 |        22.63  |      5.567 |      4.605 |
| demand   | day_ahead | smart_persistence+cal   |        0.1  |        79.656 |             6.19  |        21.784 |      5.567 |      4.544 |
| demand   | intraday  | calendar_week+cal       |        0    |        76.866 |            25.184 |        21.869 |      6.717 |      5.292 |
| demand   | intraday  | calendar_week+cal       |        0.02 |        79.327 |            22.519 |        24.764 |      6.717 |      5.355 |
| demand   | intraday  | calendar_week+cal       |        0.05 |        79.464 |            17.746 |        26.095 |      6.717 |      5.391 |
| demand   | intraday  | calendar_week+cal       |        0.1  |        78.073 |            13.953 |        24.113 |      6.717 |      5.265 |
| demand   | intraday  | hist_avg+cal            |        0    |        76.678 |            11.115 |        18.803 |      7.849 |      5.086 |
| demand   | intraday  | hist_avg+cal            |        0.02 |        79.516 |            13.023 |        20.304 |      7.849 |      5.096 |
| demand   | intraday  | hist_avg+cal            |        0.05 |        80.387 |            10.869 |        20.727 |      7.849 |      5.069 |
| demand   | intraday  | hist_avg+cal            |        0.1  |        79.925 |             9.532 |        19.652 |      7.849 |      4.952 |
| demand   | intraday  | smart_persistence+cal   |        0    |        79.816 |             5.855 |        11.714 |      3.561 |      2.699 |
| demand   | intraday  | smart_persistence+cal   |        0.02 |        79.939 |             6.378 |        11.79  |      3.561 |      2.7   |
| demand   | intraday  | smart_persistence+cal   |        0.05 |        79.845 |             6.339 |        11.802 |      3.561 |      2.702 |
| demand   | intraday  | smart_persistence+cal   |        0.1  |        79.787 |             6.02  |        11.803 |      3.561 |      2.7   |
| solar    | day_ahead | empirical_quantiles+cal |        0    |        78.168 |            13.646 |        21.519 |      6.478 |      4.698 |
| solar    | day_ahead | empirical_quantiles+cal |        0.02 |        79.971 |            14.281 |        22.704 |      6.478 |      4.71  |
| solar    | day_ahead | empirical_quantiles+cal |        0.05 |        80.529 |            10.627 |        22.728 |      6.478 |      4.646 |
| solar    | day_ahead | empirical_quantiles+cal |        0.1  |        80.01  |             6.021 |        21.39  |      6.478 |      4.481 |
| solar    | day_ahead | hist_avg+cal            |        0    |        77.066 |            15.826 |        20.441 |      6.629 |      4.762 |
| solar    | day_ahead | hist_avg+cal            |        0.02 |        80.828 |            14.36  |        22.699 |      6.629 |      4.777 |
| solar    | day_ahead | hist_avg+cal            |        0.05 |        81.321 |            14.36  |        22.117 |      6.629 |      4.687 |
| solar    | day_ahead | hist_avg+cal            |        0.1  |        80.477 |            11.235 |        20.156 |      6.629 |      4.512 |
| solar    | day_ahead | nwp_physical+cal        |        0    |        80.322 |            16.456 |        14.314 |      4.951 |      3.388 |
| solar    | day_ahead | nwp_physical+cal        |        0.02 |        82.047 |            10.549 |        15.227 |      4.951 |      3.355 |
| solar    | day_ahead | nwp_physical+cal        |        0.05 |        81.334 |             5.061 |        14.639 |      4.951 |      3.284 |
| solar    | day_ahead | nwp_physical+cal        |        0.1  |        80.503 |             3.002 |        13.846 |      4.951 |      3.238 |
| solar    | day_ahead | smart_persistence+cal   |        0    |        80.153 |             9.899 |        17.389 |      5.353 |      3.888 |
| solar    | day_ahead | smart_persistence+cal   |        0.02 |        80.892 |            10.548 |        17.999 |      5.353 |      3.91  |
| solar    | day_ahead | smart_persistence+cal   |        0.05 |        80.49  |            10.389 |        17.966 |      5.353 |      3.937 |
| solar    | day_ahead | smart_persistence+cal   |        0.1  |        79.842 |             7.292 |        17.764 |      5.353 |      3.962 |
| solar    | intraday  | empirical_quantiles+cal |        0    |        77.526 |            12.851 |        21.343 |      6.461 |      4.69  |
| solar    | intraday  | empirical_quantiles+cal |        0.02 |        79.738 |            13.328 |        22.642 |      6.461 |      4.698 |
| solar    | intraday  | empirical_quantiles+cal |        0.05 |        80.432 |            10.31  |        22.682 |      6.461 |      4.634 |
| solar    | intraday  | empirical_quantiles+cal |        0.1  |        79.777 |             5.981 |        21.184 |      6.461 |      4.47  |
| solar    | intraday  | hist_avg+cal            |        0    |        76.735 |            15.752 |        20.22  |      6.598 |      4.745 |
| solar    | intraday  | hist_avg+cal            |        0.02 |        80.568 |            14.017 |        22.545 |      6.598 |      4.757 |
| solar    | intraday  | hist_avg+cal            |        0.05 |        81.113 |            13.864 |        21.95  |      6.598 |      4.668 |
| solar    | intraday  | hist_avg+cal            |        0.1  |        80.224 |            11.159 |        20.057 |      6.598 |      4.498 |
| solar    | intraday  | nwp_physical+cal        |        0    |        80.049 |            12.84  |        13.803 |      4.962 |      3.333 |
| solar    | intraday  | nwp_physical+cal        |        0.02 |        81.547 |             8.753 |        14.471 |      4.962 |      3.311 |
| solar    | intraday  | nwp_physical+cal        |        0.05 |        81.242 |             5.204 |        14.077 |      4.962 |      3.256 |
| solar    | intraday  | nwp_physical+cal        |        0.1  |        80.398 |             3.184 |        13.377 |      4.962 |      3.218 |
| solar    | intraday  | smart_persistence+cal   |        0    |        80.946 |            10.777 |        11.386 |      3.783 |      2.631 |
| solar    | intraday  | smart_persistence+cal   |        0.02 |        81.105 |             9.558 |        11.464 |      3.783 |      2.634 |
| solar    | intraday  | smart_persistence+cal   |        0.05 |        80.965 |             8.005 |        11.479 |      3.783 |      2.637 |
| solar    | intraday  | smart_persistence+cal   |        0.1  |        80.715 |             5.862 |        11.496 |      3.783 |      2.64  |
