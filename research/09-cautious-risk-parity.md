# 09 Cautious: its own engine (risk parity), Dec 21

Why: Steady and Cautious ran the same momentum engine and held the same ETFs 79% of the time
(research/overlap-2026-12-21.md), breaking the owner's distinct-bots rule.

Tested (all 63-day windows, after fees and generic tax; 2014-2019 to choose, 2020+ to check; goal $110,000):

| Engine | 2014-2019 hit / made money | 2020+ hit / made money | Overlap with Steady |
|---|---|---|---|
| Old: momentum, more risk | 24.6% / 59% | 28.4% / 65% | 79% |
| Risk parity, 12% vol target | 1 to 2% / 64 to 68% | 2% / 64% | low |
| Risk parity, 27% vol, 150-day trend, weekly | 5.4% / 69% | 12.7% / 66% | |
| **Risk parity, 45% vol, max 1.95x, 150-day trend, weekly (chosen)** | **8.5% / 67%** | **19.5% / 66%** | **21% (above 50% on 17% of days)** |

Also tested for Steady: time-series momentum across 17 stock, sector, bond, gold and commodity funds
(4 settings): made money 59 to 67% of the time but reached $125,000 in under 1% of windows, far below its current
momentum engine (4.6% / 10.7%). Rejected; Steady keeps momentum (which is trend following) and Cautious moves.

Verdict: adopt for Cautious. It is clearly distinct, makes money more often, and keeps a real shot at its goal,
at the cost of lower goal odds than the old shared engine. Next for Cautious (Dec 28): calendar tilts and tax-aware
execution to raise its odds.
