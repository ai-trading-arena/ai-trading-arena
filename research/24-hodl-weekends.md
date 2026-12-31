# 24 HODL My Beer: decide on weekends too? (Dec 31, 2026)

Question (backlog): HODL My Beer, like every bot, decides only on stock-market days, so a Saturday crypto breakout
waits until Monday. Crypto trades every day. Would deciding every day have done better?

Setup: `scripts/research_hodl_weekends.py`, a standalone version of research 18's breakout (buy a coin the day after
its close tops its highest close of the lookback, sell after it closes below the lowest of the exit lookback; coins
held share the book equally; cash earns 4% a year; 0.35% cost per side; taxes left out, the same for both). Every
63-stock-day window from March 2018, a fresh $100,000 every 5 stock days. Today's rule (stock days, 20/10 days) against
every day with the same time span (28/14 calendar days) and with the same counts (20/10 calendar days).

| Window starts | Rule | Typical | Reaches $200K | Made money | Good case (1 in 10) |
|---|---|---|---|---|---|
| 2018-2019 (93) | Stock days 20/10 (today) | $93,844 | 8.6% | 41.9% | $172,277 |
| | Every day 28/14 | $98,058 | 2.2% | 49.5% | $164,499 |
| | Every day 20/10 | $99,956 | 4.3% | 48.4% | $163,593 |
| 2020 on (339) | Stock days 20/10 (today) | $106,196 | 13.3% | 59.6% | $232,482 |
| | Every day 28/14 | $110,573 | 13.9% | 65.2% | $225,813 |
| | Every day 20/10 | $107,608 | 11.8% | 60.2% | $211,524 |

Verdict: no change. Deciding every day makes money a bit more often, but HODL My Beer is a Moonshot Cup entry, won by
the highest value, and on that measure (reaching $200K, the good case) weekends don't help in both halves: much worse
in 2018-2019, about the same since 2020. Weekend decisions would also need weekend trading ticks to decide, not just
mark. Revisit only if a later backtest of the real engine says otherwise.
