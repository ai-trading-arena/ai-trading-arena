# W3 Whale Watcher: CEO and CFO buys, company size (Dec 22)

Question: W2 found no insider signal that beat the S&P 500. The insider-data release now records each buyer's job
(CEO, CFO, President, COO, Chair, other officer, director, 10% owner) and the company's market value at filing
time (filled for 77% of filings). Studies find insider buying works best when the CEO or CFO buys and in small
companies. Does either show up here?

## How it was tested
- Same method as W2: SEC Form 4 open-market purchases dated by **filing date**, signals from data through day t,
  trades at day t+1's open, fees and generic tax. Three-month windows every week, $100,000 start; in-sample =
  windows starting 2014 to 2019 (260), out-of-sample = 2020 onward (338).
- Pick study: every cluster of 2+ insiders and $250K+ on the first trading day of each month (12,198 cluster
  months, 2014 onward), with its next 1, 3 and 6 month return minus SPY's (open to open). Company size is the
  market value at the cluster's first filing in the window; clusters with no market value are their own bucket.
- Full-bot backtest of each rule (same engine as the live bot, the new rules as research knobs only).
- Overlap: average daily overlap with each other Claude bot's backtest holdings, 2014 onward.
- The current rule's numbers differ slightly from W2 ($102,583 vs $102,088 in-sample) because the insider
  history was rebuilt today; all rows below use the new data.

## Full-bot results (median after-tax value / bad case p10 / share of windows with a profit)
| Rule | Money in insider picks | 2014 to 2019 | 2020 onward | Picks' next month vs SPY (count): 2014-19 / 2020+ |
|---|---|---|---|---|
| **Current (3+ insiders, $1M+)** | 23% | $102,583 / $93,620 / 72% | $102,547 / $90,866 / 67% | +0.7% (106) / -1.2% (180) |
| S&P 500 only | 0% | $102,315 / $95,842 / 73% | $103,508 / $94,529 / 74% | none |
| 2+ CEO/CFO buyers, $250K+ | 10% | $101,877 / $95,425 / 68% | $103,366 / $95,139 / 75% | +0.1% (43) / -0.3% (82) |
| 2+ top officers (CEO, CFO, President, COO, Chair), $250K+ | 14% | $101,781 / $95,157 / 71% | $103,075 / $94,060 / 74% | -0.3% (60) / +0.1% (116) |
| Current, and the CEO or CFO is among the buyers | 15% | $102,254 / $95,374 / 74% | $103,241 / $94,526 / 75% | +1.0% (67) / +0.4% (114) |
| 2+ insiders incl. CEO or CFO, $1M+ | 22% | $102,364 / $95,654 / 73% | $102,415 / $92,907 / 65% | +0.5% (96) / -1.1% (183) |
| Current, company under $300M | 0% | $102,437 / $95,983 / 74% | $103,508 / $94,529 / 74% | +7.5% (3) / none |
| Current, $300M to $2B | 3% | $102,567 / $95,878 / 73% | $103,699 / $94,264 / 77% | -0.2% (15) / +2.2% (28) |
| Current, over $2B | 13% | $101,752 / $93,226 / 68% | $103,150 / $94,284 / 75% | -1.7% (60) / -0.9% (103) |
| Under $300M, $2M daily trading filter | 2% | $102,477 / $95,653 / 74% | $102,777 / $92,947 / 70% | +1.0% (11) / -7.4% (18) |
| $300M to $2B, $2M daily trading filter | 11% | $102,445 / $95,435 / 70% | $102,979 / $93,263 / 72% | -0.4% (56) / -0.0% (87) |
| Rank by dollars bought / market value | 23% | $102,583 / $93,620 / 72% | $102,641 / $91,449 / 69% | +0.7% (106) / -1.0% (180) |
| Dollars bought over 0.1% of market value | 7% | $102,074 / $94,876 / 69% | $103,231 / $93,829 / 74% | -0.1% (30) / +0.1% (54) |
| Dollars bought over 0.5% of market value | 3% | $101,862 / $95,631 / 70% | $103,716 / $94,444 / 76% | -1.5% (18) / +2.1% (19) |
| Combination: 2+ incl. CEO or CFO, under $2B, $1M+ | 3% | $102,499 / $96,493 / 73% | $103,672 / $95,920 / 76% | +2.7% (15) / +5.6% (24) |

Overlap for every rule: Cautious 31 to 33% (all through SPY), Steady, Aggressive and Moonshot 0%.

## Pick study (all 2+ insider, $250K+ clusters among stocks with a price of $5+ and $20M+ daily trading)
| Signal | 2014 to 2019: count, next month vs SPY (t) | 2020 onward: count, vs SPY (t) |
|---|---|---|
| All clusters | 321, +0.3% (0.6) | 547, -1.0% (-1.8) |
| Includes CEO or CFO | 153, +0.6% (0.9) | 268, -0.9% (-1.1) |
| No CEO or CFO | 168, +0.0% (0.0) | 279, -1.2% (-1.4) |
| 2+ CEO/CFO | 52, -0.1% (0.0) | 93, -0.3% (-0.2) |
| CEO or CFO among 3+ insiders | 103, +0.3% (0.3) | 162, +0.2% (0.2) |
| Under $300M | 7, -0.7% | 0 |
| $300M to $2B | 46, -1.7% (-0.8) | 67, +1.6% (0.7) |
| Over $2B | 216, +0.1% (0.2) | 362, -1.1% (-1.9) |
| No market value | 52, +3.0% (1.9) | 118, -2.3% (-1.6) |
| Dollars / market value, top fifth | 16, -1.1% (-0.4) | 18, +9.7% (3.0) |
| Dollars / market value, the rest | 253, -0.1% (-0.2) | 411, -1.1% (-1.8) |
| Dollars / market value over 0.5% | 37, -1.4% (-0.6) | 40, +4.1% (1.2) |
| CEO or CFO, under $2B | 25, +0.8% (0.3) | 41, +0.7% (0.3) |

With a looser $2M daily-trading filter (more small companies), every signal above is at or below SPY since 2020:
the top fifth by dollars / market value drops to -0.2% (63 picks), CEO or CFO under $2B to -1.9% (151), under
$300M to -4.5% (55). Three and six months out, almost every signal trails SPY in both periods.

## Coverage and survivorship (share of 2+ insider, $250K+ clusters)
| Company size | Clusters 2014-19 / 2020+ | Has prices | Passes $20M trading | Passes $2M trading |
|---|---|---|---|---|
| Under $300M | 1,874 / 1,669 | 11% / 19% | 0.4% / 0.0% | 1.7% / 3.3% |
| $300M to $2B | 1,560 / 1,587 | 15% / 23% | 2.9% / 4.2% | 11.7% / 16.6% |
| Over $2B | 1,094 / 1,305 | 21% / 33% | 19.7% / 27.7% | 20.9% / 31.7% |
| No market value | 1,478 / 1,631 | 17% / 26% | 3.5% / 7.2% | 10.8% / 16.9% |

Prices exist only for stocks that ever had a $1M+ cluster and that Yahoo still has, so delisted companies (most
often small ones) are missing. The small-company bucket the studies point to is almost untestable here: 7 liquid
picks in 2014 to 2019 and none since 2020. Missing losers mean the real picks are probably worse than shown.

## Noise
14 full-bot rules and about 40 pick-study cuts (20 signals at two trading filters) were tried. At that many tries,
one or two t-values near 2 to 3 appear by chance. The only cuts positive in both periods (CEO or CFO among 3+,
CEO or CFO under $2B, and the combination built from them after seeing these results) have t-values under 1 per
period, or fewer than 25 picks, and they flip negative with the $2M filter. The out-of-sample gains over the
current rule (up to $1,169) are under the $1,500 noise bar from W2, no rule beats the current one in-sample, and
every rule that gains holds 0 to 15% in picks: they win by holding more SPY, not by better picks.

## Conclusion
**No change.** CEO and CFO buys and company size do not give Whale Watcher a reliable edge in this data. No rule
beats both the current rule and the S&P 500 in both periods by more than noise, and the ones that come closest
are an S&P 500 fund with a few insider picks on the side. Following the CEO and CFO ("current, and the CEO or CFO
is among the buyers") was the most sensible-looking idea: its picks were ahead of SPY in both periods, but by too
little (+1.0% and +0.4% a month on 67 and 114 picks) to tell from luck, and the full bot still trailed SPY since
2020. The real gap is data: the small and delisted companies where the effect should live have almost no prices.
Next step is prices for those (backlog), then re-run this study before changing the bot.
