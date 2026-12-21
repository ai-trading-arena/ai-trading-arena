# 10. Fed decision days (Dec 21, 2026)

**Question:** the S&P 500 moves more on Fed rate decision days (since 2021: 0.96% on average vs 0.75% on other days; over 1% on 41% of Fed days vs 26%). Does Steady do better if it shrinks its book on the day before and the day of each decision?

**Setup:** new optional setting `fed_day_scale` in `arena/strategies.py` (momentum engine), off by default. Fed dates from `data/events.json` (federalreserve.gov, 2021 on, 49 decisions in the price history). Steady's 63-day windows since 2021-01-01 (287 windows), goal $125,000.

| Fed-day size | Goal hit | Made money | Typical | Bad case (1 in 10) | Good case (1 in 10) |
|---|---|---|---|---|---|
| unchanged (today) | 12.5% | 63.4% | $103,920 | $89,570 | $126,796 |
| 75% | 12.5% | 64.8% | $104,067 | $89,978 | $126,538 |
| 50% | 11.5% | 61.7% | $103,677 | $90,487 | $126,438 |
| about 0% (all out) | 11.2% | 64.8% | $103,302 | $90,487 | $126,338 |

**Decision:** no change. The best variant (75%) moves the typical result by $147 with the same goal odds, well inside the noise of 49 events and overlapping windows; cutting harder lowers the goal odds. Fed days are bumpier, but in both directions. The setting stays available, off. Cautious (risk parity) was not tested; its book is already capped at 60% per fund.
