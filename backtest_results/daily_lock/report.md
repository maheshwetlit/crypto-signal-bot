# Profit-booking variants (2026-12-05 12:42 UTC)

Both windows were already used, so this is a comparison, not proof. A change should help in BOTH windows.

## v12 daily dip-in-trend (8 slots)
| variant | window | trades | win_rate | avg_trade_pct | profit_factor | net_usd | months_profitable_pct | return_pct | max_dd_pct |
|---|---|---|---|---|---|---|---|---|---|
| v12 now (bounce exit) | DEV | 290 | 68.6 | 3.435 | 1.57 | 343.1 | 69.2 | 34.3 | -10.4 |
| v12 now (bounce exit) | POST | 155 | 63.2 | 0.469 | 1.19 | 84.2 | 66.7 | 8.4 | -6.5 |
| lock at +1 ATR -> trail 1 ATR | DEV | 290 | 70.0 | 3.257 | 1.54 | 314.1 | 69.2 | 31.4 | -10.9 |
| lock at +1 ATR -> trail 1 ATR | POST | 158 | 64.6 | 0.418 | 1.19 | 79.8 | 66.7 | 8.4 | -6.3 |
| lock at +1 ATR -> trail 1.5 ATR | DEV | 290 | 67.6 | 3.29 | 1.53 | 313.7 | 69.2 | 31.4 | -10.4 |
| lock at +1 ATR -> trail 1.5 ATR | POST | 158 | 63.3 | 0.535 | 1.21 | 91.8 | 66.7 | 9.3 | -6.2 |
| lock at +2 ATR -> trail 1 ATR | DEV | 290 | 68.6 | 3.435 | 1.57 | 343.1 | 69.2 | 34.3 | -10.4 |
| lock at +2 ATR -> trail 1 ATR | POST | 155 | 63.2 | 0.469 | 1.19 | 84.2 | 66.7 | 8.4 | -6.5 |
| lock at +2 ATR -> trail 1.5 ATR | DEV | 290 | 68.6 | 3.435 | 1.57 | 343.1 | 69.2 | 34.3 | -10.4 |
| lock at +2 ATR -> trail 1.5 ATR | POST | 155 | 63.2 | 0.469 | 1.19 | 84.2 | 66.7 | 8.4 | -6.5 |


## Majors module (BTC/ETH/SOL/BNB)
| variant | window | trades | win_rate | avg_trade_pct | profit_factor | net_usd | months_profitable_pct | return_pct | max_dd_pct |
|---|---|---|---|---|---|---|---|---|---|
| majors now (trail 3 ATR) | DEV | 102 | 30.4 | 1.603 | 1.31 | 221.4 | 26.9 | 22.1 | -23.8 |
| majors now (trail 3 ATR) | POST | 46 | 54.3 | 3.629 | 2.15 | 254.9 | 57.1 | 50.0 | -10.9 |
| lock at +2 ATR -> trail 1 ATR | DEV | 142 | 45.1 | 0.192 | 1.05 | 45.3 | 34.6 | 4.5 | -21.3 |
| lock at +2 ATR -> trail 1 ATR | POST | 78 | 51.3 | 2.244 | 1.69 | 278.6 | 41.2 | 35.9 | -10.9 |
| lock at +2 ATR -> trail 1.5 ATR | DEV | 128 | 43.0 | 0.742 | 1.18 | 146.5 | 38.5 | 14.6 | -22.2 |
| lock at +2 ATR -> trail 1.5 ATR | POST | 68 | 55.9 | 3.056 | 1.94 | 315.7 | 62.5 | 39.9 | -9.2 |
| lock at +3 ATR -> trail 1 ATR | DEV | 129 | 37.2 | 0.354 | 1.1 | 76.5 | 46.2 | 7.6 | -18.2 |
| lock at +3 ATR -> trail 1 ATR | POST | 67 | 46.3 | 3.798 | 2.01 | 385.4 | 58.8 | 47.3 | -9.3 |
| lock at +3 ATR -> trail 1.5 ATR | DEV | 122 | 33.6 | 0.559 | 1.15 | 125.9 | 42.3 | 12.6 | -22.4 |
| lock at +3 ATR -> trail 1.5 ATR | POST | 62 | 48.4 | 3.863 | 2.04 | 349.3 | 56.2 | 43.4 | -9.2 |
| lock at +4 ATR -> trail 1 ATR | DEV | 118 | 33.1 | 0.638 | 1.12 | 86.6 | 46.2 | 8.7 | -18.2 |
| lock at +4 ATR -> trail 1 ATR | POST | 65 | 47.7 | 3.591 | 2.0 | 354.2 | 50.0 | 43.9 | -10.1 |
| lock at +4 ATR -> trail 1.5 ATR | DEV | 114 | 31.6 | 0.75 | 1.2 | 148.7 | 42.3 | 14.9 | -20.6 |
| lock at +4 ATR -> trail 1.5 ATR | POST | 62 | 48.4 | 3.474 | 1.93 | 306.7 | 56.2 | 38.9 | -9.8 |
