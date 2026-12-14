"""
All settings in one place. Values marked ILLUSTRATIVE are placeholders:
replace them with a real battery datasheet / quotation before reporting results.
"""
DT = 0.25                      # hours per slot (15 minutes)
SLOTS = 96                     # slots per day

# ---- plant -----------------------------------------------------------------
PLANT_KW = 500                 # AC export capacity (kW) - 250 kW to 1 MW rooftop band
PEAK_YIELD_KWH_PER_KW = 4.5    # energy of a clear day per kW (ILLUSTRATIVE, check with NASA POWER / pvlib)

# ---- battery (ILLUSTRATIVE, LFP) ----------------------------------------------
E_CAP = 1000.0                 # kWh
P_MAX = 500.0                  # kW charge and discharge
SOC_MIN, SOC_MAX = 0.10, 0.90
ETA_C, ETA_D = 0.95, 0.95      # round trip about 90 %
CYCLES, DOD = 6000, 0.80       # rated cycle life at this depth of discharge
PRICE_USD_PER_KWH = 250        # installed price (ILLUSTRATIVE)
LKR_PER_USD = 341.09           # rate used in the PUCSL Aug 2026 decision
C_DEG = PRICE_USD_PER_KWH * LKR_PER_USD * E_CAP / (2 * CYCLES * E_CAP * DOD)   # LKR per kWh moved

# ---- tariff: PUCSL feed-in tariff decision, Aug 2026 (rooftop + BESS, >250 kW to 1 MW) ----
PRIORITY_START, PRIORITY_END = 17.5, 21.5          # 17:30-21:30, keep as a setting (PUCSL may move it)
PRICE_PRIORITY, PRICE_OTHER = 45.53, 15.81         # LKR/kWh
EXPORT_CAP_KWH_PER_KW_30D = 123                     # monthly export cap for BESS schemes
DAILY_EXPORT_BUDGET = EXPORT_CAP_KWH_PER_KW_30D * PLANT_KW / 30   # simple even split per day

# ---- curtailment events (simulated until Component 1 provides them) ------------
CURT_START, CURT_END = 9.0, 15.0                    # hours
CURT_LIMIT_RANGE = (0.1, 0.5)                       # export limit as a share of PLANT_KW


def tariff(slot):
    h = slot * DT
    return PRICE_PRIORITY if PRIORITY_START <= h < PRIORITY_END else PRICE_OTHER


def terminal_value():
    """Value (LKR/kWh) of energy left in the battery at the end of the horizon:
    it could at least be exported at the normal price later."""
    return PRICE_OTHER * ETA_D
