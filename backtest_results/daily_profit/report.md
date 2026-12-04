# Profit-booking variants (2026-12-04 15:20 UTC)

Both windows were already used, so this is a comparison, not proof. A change should help in BOTH windows.

## v12 daily dip-in-trend (8 slots)
| variant | window | trades | win_rate | avg_trade_pct | profit_factor | net_usd | months_profitable_pct | return_pct | max_dd_pct |
|---|---|---|---|---|---|---|---|---|---|
| v12 now (8 slots, bounce exit) | DEV | 290 | 68.6 | 3.435 | 1.57 | 343.1 | 69.2 | 34.3 | -10.4 |
| v12 now (8 slots, bounce exit) | POST | 152 | 62.5 | 0.278 | 1.13 | 58.7 | 64.7 | 6.8 | -6.5 |
| + take profit 5% | DEV | 305 | 76.1 | 1.298 | 1.14 | 69.2 | 65.4 | 6.9 | -13.5 |
| + take profit 5% | POST | 173 | 71.1 | -0.102 | 1.05 | 17.3 | 72.2 | 1.6 | -5.9 |
| + take profit 10% | DEV | 294 | 71.8 | 2.383 | 1.42 | 228.1 | 73.1 | 22.8 | -10.6 |
| + take profit 10% | POST | 161 | 66.5 | 0.656 | 1.28 | 108.9 | 66.7 | 8.9 | -6.0 |
| + take profit 15% | DEV | 293 | 71.0 | 3.155 | 1.59 | 330.4 | 69.2 | 33.0 | -10.9 |
| + take profit 15% | POST | 155 | 63.9 | 0.605 | 1.19 | 84.0 | 66.7 | 8.1 | -6.5 |
| + trailing stop 2 ATR | DEV | 301 | 67.8 | 3.417 | 1.55 | 338.8 | 69.2 | 33.9 | -8.8 |
| + trailing stop 2 ATR | POST | 160 | 62.5 | 0.454 | 1.15 | 73.7 | 61.1 | 8.2 | -6.3 |
| + trailing stop 3 ATR | DEV | 291 | 68.0 | 3.172 | 1.47 | 292.2 | 69.2 | 29.2 | -10.4 |
| + trailing stop 3 ATR | POST | 153 | 62.7 | 0.322 | 1.15 | 65.7 | 64.7 | 7.5 | -6.7 |
| + TP 10% + trail 2 ATR | DEV | 303 | 70.6 | 2.326 | 1.39 | 217.8 | 69.2 | 21.8 | -9.3 |
| + TP 10% + trail 2 ATR | POST | 166 | 66.3 | 0.67 | 1.26 | 105.0 | 66.7 | 8.6 | -5.7 |


## Majors module (BTC/ETH/SOL/BNB)
| variant | window | trades | win_rate | avg_trade_pct | profit_factor | net_usd | months_profitable_pct | return_pct | max_dd_pct |
|---|---|---|---|---|---|---|---|---|---|
| majors now (trail 3 ATR, no TP) | DEV | 102 | 30.4 | 1.603 | 1.31 | 221.4 | 26.9 | 22.1 | -23.8 |
| majors now (trail 3 ATR, no TP) | POST | 46 | 54.3 | 3.629 | 2.15 | 254.9 | 57.1 | 43.2 | -10.9 |
| + take profit 10%, re-enter | DEV | 208 | 49.0 | 0.13 | 1.04 | 42.4 | 38.5 | 4.2 | -20.0 |
| + take profit 10%, re-enter | POST | 117 | 56.4 | 1.65 | 1.56 | 305.1 | 47.1 | 31.9 | -8.5 |
| + take profit 20%, re-enter | DEV | 151 | 38.4 | 0.763 | 1.19 | 189.0 | 46.2 | 18.9 | -15.7 |
| + take profit 20%, re-enter | POST | 78 | 46.2 | 3.014 | 1.84 | 383.7 | 58.8 | 41.6 | -9.0 |
| + take profit 30%, re-enter | DEV | 125 | 35.2 | 0.515 | 1.15 | 112.4 | 34.6 | 11.2 | -23.4 |
| + take profit 30%, re-enter | POST | 59 | 47.5 | 4.573 | 2.53 | 498.7 | 55.6 | 54.4 | -8.1 |
| trail 2 ATR | DEV | 125 | 37.6 | 0.698 | 1.24 | 160.9 | 34.6 | 16.1 | -17.8 |
| trail 2 ATR | POST | 65 | 46.2 | 2.855 | 2.18 | 319.9 | 70.6 | 37.6 | -10.9 |
| trail 4 ATR | DEV | 77 | 31.2 | 2.506 | 1.41 | 243.7 | 33.3 | 24.4 | -25.8 |
| trail 4 ATR | POST | 41 | 51.2 | 4.148 | 2.11 | 237.0 | 58.3 | 41.2 | -12.7 |
