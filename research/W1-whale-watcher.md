# W1 Whale Watcher: insider buying clusters

Owner request, Dec 20. Joins Season 1 on Jan 4 win or lose.

## Rule
On the first trading day of each month, look at SEC Form 4 open-market purchases **filed** in the last
30 days (filing date, so no look-ahead). A stock qualifies when **3 or more different insiders** bought
**$1M+ in total**. Keep stocks priced $5+ with $20M+ average daily dollar volume, rank by dollars bought,
hold up to 8 equally weighted for the month (12.5% each), and put unused slots in SPY. 25% trailing stop.

## Data
209,019 purchase filings (Jan 2013 to Mar 2026) from SEC's quarterly data sets; prices for 769 of 3,314
cluster stocks (Yahoo has no history for many delisted names). Survivorship bias: missing delisted stocks
probably flatter the results. From Dec 20 a nightly feed reads new Form 4s from EDGAR's daily index
(`scripts/fetch_insiders.py --recent N`) so live picks use fresh filings.

## Settings tested (chosen on 2014 to 2019, checked on 2020 onward)
| Setting | 2014 to 2019: made money / median | 2020 onward: made money / median |
|---|---|---|
| 2+ insiders, 30 days, $1M (first try) | 67% / $102,280 | 61% / $101,876 |
| 60-day lookback | 64% / $102,199 | 52% / $100,695 |
| 90-day lookback | 62% / $101,682 | 51% / $100,292 |
| $250K clusters | 61% / $101,699 | 57% / $101,379 |
| **3+ insiders (chosen)** | **70% / $102,119** | **66% / $102,191** |
| 60 days, $250K, top 10 | 61% / $102,091 | 52% / $100,527 |
| No stop-loss | 68% / $102,537 | 60% / $101,882 |
| S&P 500 | 73% / $102,326 | 74% / $103,525 |

## Result (all windows since 2014, after fees and generic tax)
Made money in 67.6% of three-month windows (S&P 500: 73.4%), median $102,154 (S&P: $102,798),
long run 4.2% a year (S&P: 11.1%), worst drop 46%. Honest read: following the whales has **not** beaten
simply buying the index. Clusters are rare (about 3 a month qualify on average), so much of the time it
holds SPY anyway, and the picks it makes lag the index after costs and short-term taxes.

## Ideas for the analyst (within bounds, during the season)
Rank by insider seniority (CEO/CFO buys), require buying into a price drop, or hold 2 to 3 months.
