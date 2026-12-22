# W2 Whale Watcher: stronger insider signals? (Dec 22)

Question: Whale Watcher (3+ insiders, $1M+, filed in the last 30 days, top 8, monthly, SPY in empty slots,
25% stop) ends about level with simply owning the S&P 500. Can a sharper insider signal, a different holding
period, sizing, filters or fallback make it stronger while staying an insider strategy?

## How it was tested
- Same data and engine as W1: SEC Form 4 open-market purchases dated by **filing date**; signals from data
  through day t, trades at day t+1's open; fees and generic tax as in every backtest.
- Three-month windows every week, $100,000 start. In-sample = windows starting 2014 to 2019 (260),
  out-of-sample = 2020 onward (338). Settings were judged in-sample first.
- Two views: (1) the full bot in the backtest (results below), and (2) a "pick study": every stock the rule
  would buy, its return over the next month (and 3 and 6 months) minus SPY's. The pick study shows whether the
  insider signal itself has an edge, without the SPY filler hiding it.
- Overlap: average daily overlap of the bot's backtest holdings with each other Claude bot's, 2014 onward.
- The data has insider roles (Officer, Director, 10% owner) but not titles (CEO vs CFO) or market cap, so
  "officers" stands in for CEO/CFO and "dollars bought per dollar of daily trading" stands in for size vs
  market cap.

## Results (median after-tax value / bad case p10 / share of windows with a profit)
| Variant | Money in insider picks | 2014 to 2019 | 2020 onward |
|---|---|---|---|
| **Current rule** | 25% | $102,088 / $93,817 / 70% | $102,154 / $90,607 / 66% |
| S&P 500 only | 0% | $102,315 / $95,842 / 73% | $103,508 / $94,529 / 74% |
| 2+ insiders | 47% | $102,280 / $93,068 / 67% | $101,652 / $88,986 / 60% |
| 5+ insiders | 11% | $102,102 / $97,288 / 73% | $102,659 / $93,245 / 67% |
| $5M+ bought | 9% | $102,177 / $95,411 / 70% | $102,688 / $92,076 / 72% |
| 2+ officers in the cluster | 12% | $101,878 / $94,659 / 67% | $103,356 / $94,182 / 71% |
| Ignore 10% owners (funds) | 22% | $101,867 / $92,729 / 70% | $102,923 / $92,613 / 69% |
| Rank by dollars per dollar traded (same picks: rarely more than 8 qualify) | 25% | $102,088 / $93,817 / 70% | $102,154 / $90,607 / 66% |
| Weight by dollars bought | 21% | $101,834 / $92,033 / 67% | $102,228 / $89,232 / 65% |
| 14-day lookback | 8% | $102,437 / $95,132 / 72% | $103,092 / $92,814 / 72% |
| Weekly refresh, hold about 30 days per filing | 25% | $102,635 / $93,917 / 70% | $102,619 / $91,733 / 69% |
| Weekly refresh, hold about 60 days | 52% | $102,667 / $94,638 / 70% | $101,873 / $87,076 / 61% |
| Weekly refresh, hold about 90 days | 74% | $101,384 / $91,709 / 62% | $101,095 / $82,269 / 54% |
| Top 4 / top 10 | 43% / 20% | $102,092 / 71% ; $102,305 / 71% | $100,968 / 57% ; $102,522 / 67% |
| $5M+ / $50M+ daily trading | 37% / 17% | $102,313 / 72% ; $102,038 / 69% | $101,426 / 59% ; $102,869 / 70% |
| Skip stocks down 30%+ in 3 months | 22% | $101,862 / $94,078 / 67% | $102,171 / $91,201 / 67% |
| Only stocks down 3%+ in the last week (2+ insiders) | 11% | $102,988 / $96,721 / 75% | $103,229 / $93,374 / 71% |
| Cash instead of SPY when no picks | 25% | $100,153 / $97,464 / 54% | $100,000 / $95,688 / 47% |
| Half SPY, half cash | 25% | $101,239 / $95,600 / 70% | $101,200 / $93,736 / 63% |
| 15% stop / no stop | 25% | $101,758 / 66% ; $102,088 / 70% | $101,825 / 63% ; $102,293 / 67% |

Pick study (each pick's next-month return minus SPY's): current rule +0.4% a month in-sample (107 picks),
**-1.3% out of sample** (176 picks). Holding longer is worse: 3 months -2.2% / -2.0%, 6 months -4.4% / -8.4%.
Across every cluster of 2+ insiders and $250K+ (1,249 picks), no feature beat SPY in both periods with any
confidence: number of insiders, dollars, dollars vs trading volume, officers, funds, recent drop, filing age
and liquidity all flip sign or sit within noise (the best, "down 5%+ in the last week", is +3.9% in-sample
but +0.4% out of sample, t about 0.3). "Opportunistic" vs "routine" insiders (Cohen, Malloy and Pomorski 2012)
does not separate anything here: 99% of clusters are already opportunistic.

Overlap with the other bots stays low for every variant: Cautious 32 to 33% (through SPY), Steady 0.1%,
Aggressive and Moonshot 0%.

## Biases to keep in mind
- **Survivorship:** only 19% of qualifying clusters (2014 to 2019) and 31% (2020 onward) have prices; most
  missing names are small or delisted. Delisted losers are probably missing, so the true picks are likely
  worse than shown, not better.
- **Look-ahead:** none found. Filings are dated by filing date and trade the next open.
- **Selection:** about 40 variants were tried; a few out-of-sample wins of $1,000 to $1,500 are what chance
  alone would produce at this many tries.

## Conclusion
**No change.** Every variant that looks better does so by holding less of the insider picks and more SPY:
the picks themselves have trailed SPY since 2020, and nothing in this data (signal strength, freshness,
sizing, filters) turns them into a reliable edge among liquid stocks. Shrinking the picks further would make
Whale Watcher an S&P 500 copy with a small insider garnish, not a stronger insider strategy, so the W1 rule
stays: it is honest about what following the whales does. Cash as a fallback is clearly worse; keep SPY.

Where a real edge might be (needs better data, not more tuning): officer titles (CEO and CFO) from the Form 4
XML, market cap, and prices for small and delisted stocks, since academic insider effects are strongest in
small companies that the $20M liquidity filter and the missing prices leave out.
