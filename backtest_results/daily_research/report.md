# Rule variants — research (2026-12-03 14:18 UTC)

DEV = clean development window. POST = the holdout already used once on 2026-11-24, so it is **not independent proof**; a change counts only if it helps in BOTH windows and then in forward paper trading.

| variant | window | trades | win_rate | avg_R | profit_factor | net_usd | months_profitable_pct | return_pct | max_dd_pct | avg_open |
|---|---|---|---|---|---|---|---|---|---|---|
| v12 as deployed | DEV 2023–Jun 2025 | 237 | 66.7 | 0.093 | 1.45 | 234.6 | 69.2 | 23.5 | -9.9 | 1.55 |
| v12 as deployed | POST Jul 2025– (seen) | 124 | 61.3 | 0.021 | 1.09 | 29.5 | 58.8 | 3.6 | -5.6 | 1.41 |
| BTC filter SMA50 | DEV 2023–Jun 2025 | 164 | 68.3 | 0.138 | 1.77 | 245.5 | 72.0 | 24.6 | -10.9 | 1.08 |
| BTC filter SMA50 | POST Jul 2025– (seen) | 80 | 56.2 | 0.003 | 1.0 | 0.0 | 62.5 | 1.2 | -6.3 | 1.01 |
| BTC filter SMA100 | DEV 2023–Jun 2025 | 170 | 65.3 | 0.105 | 1.55 | 187.3 | 64.0 | 18.7 | -10.6 | 1.14 |
| BTC filter SMA100 | POST Jul 2025– (seen) | 90 | 61.1 | 0.036 | 1.15 | 36.0 | 62.5 | 4.2 | -6.3 | 1.04 |
| max 3 same direction | DEV 2023–Jun 2025 | 177 | 63.8 | 0.079 | 1.35 | 143.0 | 65.4 | 14.3 | -9.1 | 1.17 |
| max 3 same direction | POST Jul 2025– (seen) | 103 | 61.2 | 0.003 | 1.0 | 0.5 | 52.9 | 1.1 | -4.4 | 1.17 |
| breakeven at +1R | DEV 2023–Jun 2025 | 237 | 66.7 | 0.093 | 1.45 | 234.6 | 69.2 | 23.5 | -9.9 | 1.55 |
| breakeven at +1R | POST Jul 2025– (seen) | 124 | 61.3 | 0.021 | 1.09 | 29.5 | 58.8 | 3.6 | -5.6 | 1.41 |
| breakeven at +0.5R | DEV 2023–Jun 2025 | 238 | 66.0 | 0.093 | 1.46 | 235.0 | 69.2 | 23.5 | -9.9 | 1.54 |
| breakeven at +0.5R | POST Jul 2025– (seen) | 124 | 60.5 | 0.016 | 1.06 | 22.0 | 58.8 | 3.0 | -6.1 | 1.4 |
| slots 6 (max 8) | DEV 2023–Jun 2025 | 267 | 67.4 | 0.099 | 1.51 | 286.3 | 69.2 | 28.6 | -10.0 | 1.76 |
| slots 6 (max 8) | POST Jul 2025– (seen) | 144 | 61.1 | 0.016 | 1.06 | 25.3 | 64.7 | 3.4 | -6.6 | 1.68 |
| slots fixed 8 | DEV 2023–Jun 2025 | 290 | 68.6 | 0.107 | 1.57 | 343.1 | 69.2 | 34.3 | -10.4 | 1.9 |
| slots fixed 8 | POST Jul 2025– (seen) | 152 | 62.5 | 0.031 | 1.13 | 58.7 | 64.7 | 6.1 | -6.5 | 1.76 |
| BTC SMA50 + slots 6 (max 8) | DEV 2023–Jun 2025 | 188 | 69.1 | 0.149 | 1.88 | 312.1 | 72.0 | 31.2 | -10.7 | 1.23 |
| BTC SMA50 + slots 6 (max 8) | POST Jul 2025– (seen) | 93 | 58.1 | 0.007 | 1.02 | 5.4 | 62.5 | 1.9 | -6.4 | 1.18 |
| BTC SMA50 + max 3 same dir | DEV 2023–Jun 2025 | 124 | 65.3 | 0.116 | 1.57 | 149.4 | 72.0 | 14.9 | -10.2 | 0.83 |
| BTC SMA50 + max 3 same dir | POST Jul 2025– (seen) | 63 | 58.7 | 0.004 | 1.01 | 1.1 | 56.2 | 1.2 | -4.8 | 0.77 |
