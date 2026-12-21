# 03 Aggressive: its own engine (swing trading), Dec 21

Why: Aggressive and Moonshot ran the same momentum engine and held the same names on about 23% of days.

Engine: 3x index funds (TQQQ, UPRO, SOXL, TECL, TNA, FAS, UDOW). Buy when a fund is above its 200-day average and
its 2-day RSI is deeply oversold; sell when RSI recovers above 70, the price closes above its 5-day average, or after
10 trading days. Up to 3 positions, equal weight, 1.6x gross (margin rules trim further). Between trades the money waits
in the Nasdaq-100 (QQQ).

| Version (goal $250,000) | 2014-2019 hit / made money / typical | 2020+ hit / made money / typical |
|---|---|---|
| Old momentum engine | 0% / 53% / $101,432 | 0% / 61% / $107,389 |
| Swing, RSI < 10, 2 slots, wait in T-bills | 0% / 55% / $100,519 | 0% / 73% / $105,932 |
| **Swing, RSI < 5, 3 slots, wait in QQQ (chosen)** | **0% / 67% / $104,644** | **0% / 66% / $106,946** |
| (12 versions tested in all) | | |

Overlap after the change: Moonshot 0%, Steady 8% (above 50% on 8% of days), Cautious 24% (7% of days).

Verdict: adopt. Clearly distinct and better at making money; still no path to $250,000 in 3 months. Next (Dec 27):
leveraged-ETF decay rules and deadline-aware sizing.

## Review check (Dec 21, later)
Margin headroom tested (`max_margin_use` 0.95, 0.90, 0.85): no change in goal hits or made-money rate, slightly lower medians. Forced margin sales happened on only 3 days in two years, so the knob stays off.
