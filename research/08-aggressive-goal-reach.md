# 08 Aggressive: can the swing engine reach $250,000? (Dec 21, 2026)

Goal: $250,000 from $100,000 in 63 trading days (+150%). Charter: swing trading on leveraged ETFs, margin allowed.

New optional setting: `idle_risk_on` holds a 3x fund while waiting for a dip, only when that fund is above its own trend line (`idle_trend_sma`), sized by `idle_scale`. Off by default.

| Variant | In: goal | In: $150K+ | In: made money | Out: goal | Out: $150K+ | Out: made money | Out: lost half |
|---|---|---|---|---|---|---|---|
| Current (waits in QQQ) | 0% | 0% | 67% | 0% | 0% | 66% | 0% |
| Waits in TQQQ when trending | 0% | 0% | 64% | 0% | 2% | 63% | 0% |
| TQQQ, 1 slot | 0% | 0% | 63% | 0% | 3% | 62% | 2% |
| TQQQ, 2 slots, gross 2.0 | 0% | 0% | 64% | 0% | 2% | 63% | 2% |
| Waits in SOXL when trending | 0% | 1% | 57% | 1.8% | 9% | 57% | 4% |
| TQQQ, entry RSI 10 | 0% | 0% | 64% | 0% | 2% | 62% | 0% |
| TQQQ at 1.3x | 0% | 1% | 63% | 0% | 7% | 60% | 0% |
| TQQQ, 100-day trend | 0% | 0% | 62% | 0% | 1% | 64% | 0% |

## Decision
No change. Nothing reached the goal in 2014-2019 (the period used to choose). The SOXL variant's 1.8% since 2020 comes from the recent chip boom, so it fails the in-sample test, and it would also push Aggressive toward Moonshot's holdings.

## Why the goal is out of reach
+150% in a quarter needs about 40% from the market at the most leverage margin allows on 3x funds (about 4x), or a single sector up 50%+. That has happened only a handful of times since 2014, and a dip-buying engine is out of the market for most of those runs. Reaching it would take a different charter (concentrated trend riding, options) or a lower goal: both are owner decisions.

## Owner decision (Dec 21)
Keep Aggressive as is: same goal ($250,000) and swing-trading charter. Do not propose lowering the goal or changing the charter again unless the owner raises it.
