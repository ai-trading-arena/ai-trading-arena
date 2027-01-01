# 25 Staccato: more upside for the Active Alpha Cup (Jan 1, 2027)

Why: the Active Alpha Cup goes to the single highest value, and Staccato (swing trades on 3x funds, waits in the
Nasdaq-100 between trades) rarely finishes far ahead: in a good quarter (1 in 10) about $117K.

Setup: `scripts/research_staccato_idle.py`, today's settings with four knobs varied: max_gross 1.6 or 2.0, the fund
it waits in (QQQ or QLD, the 2x Nasdaq-100 fund), 3 or 2 slots, entry when RSI(2) is below 5 or 10. Every 63-day
window since 2014, after tax; 2014-2019 in sample, 2020 on out of sample.

| Variant | 2014-19 typical | above $115K | bad case (1 in 10) | 2020+ typical | above $115K | above $120K | bad case |
|---|---|---|---|---|---|---|---|
| Today (QQQ, 3 slots, RSI < 5) | $104,720 | 5.0% | $89,964 | $107,105 | 23.9% | 5.9% | $84,486 |
| QQQ, 2 slots, RSI < 10 | $103,668 | 7.3% | $87,983 | $110,166 | 33.9% | 18.0% | $84,053 |
| QLD, 3 slots, RSI < 5 | $106,816 | 21.2% | $85,679 | $107,479 | 35.7% | 24.5% | $75,451 |
| QLD, 2 slots, RSI < 10 | $106,613 | 22.7% | $84,811 | $110,417 | 40.1% | 23.9% | $73,449 |

max_gross 2.0 changed almost nothing (it rarely binds). Full table in the script's output.

Verdict: waiting in QLD instead of QQQ raises the odds of a big quarter in both halves (above $115K: 5% to 21-23%
in sample, 24% to 36-40% out of sample) and the typical result, but the bad case falls by about $9K since 2020.
For a cup won by the highest value that trade is worth it, and it stays inside Staccato's charter (leveraged ETFs).
Not adopted tonight: it waits until after opening day (no risky changes Jan 3), then needs the overlap check
against Tempo and Distortion and the usual changelog and bot text. Queued in the backlog.
