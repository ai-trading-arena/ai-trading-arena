# W4 Whale Watcher on the fuller price data (Dec 23)

Question: the insider-data release was rebuilt with Alpaca prices for the stocks Yahoo couldn't price. Prices now
cover 3,084 of 3,308 insider-cluster stocks (Yahoo 767, Alpaca 2,317, none 224). W3 said the real gap was data;
with the gap mostly filled, does any W3 idea (company size, CEO and CFO buys, dollars bought vs company size, a
looser trading filter) now beat both the current rule and the S&P 500? And why did the current rule get worse?

## How it was tested
- Same method as W2 and W3: SEC Form 4 open-market purchases dated by **filing date**, signals from data through
  day t, trades at day t+1's open, fees and generic tax. Three-month windows every week, $100,000 start;
  in-sample = windows starting 2014 to 2019 (260), out-of-sample = 2020 onward (338). Noise bar from W2: gains
  under about $1,500 out of sample are what chance gives at this many tries.
- Full-bot backtest of each rule through the same engine as the live bot (`arena.backtest.Sim`, the bot's
  25% stop and rebalance band); the variant targets were built by a research script that reproduces the live
  rule's targets exactly (0 of 3,263 days differ) before changing one thing at a time.
- Pick study: each pick's return from the open after the monthly refresh to the open after the next one, minus
  SPY's over the same days (count, average, t-value).
- Company size is the market value at the cluster's first filing in the window (empty for about 30% of picks).
- Cross-check: the current rule with Alpaca-priced stocks removed gives $102,584 / $102,530, the same as W3's
  Yahoo-only numbers ($102,583 / $102,547), so the engine and method match and the change comes from the data.

## Full-bot results (median after-tax value / bad case p10 / share of windows with a profit)
"Picks" = average share of money in insider picks (the rest is SPY). Pick study = next month vs SPY, count, average
and t-value, 2014-19 / 2020+. Full run = one account 2014 to Dec 2026: yearly growth, worst drop.

| Rule | Picks | 2014 to 2019 | 2020 onward | Pick study | Full run |
|---|---|---|---|---|---|
| **Current (3+ insiders, $1M+, $20M daily trading)** | 57% | $101,521 / $92,827 / 61% | $100,371 / $88,359 / 52% | 261, +0.0% (0.0) / 411, -1.5% (-2.2) | 0.7%, -45% |
| S&P 500 only | 0% | $102,326 / $95,818 / 73% | $103,525 / $94,253 / 74% | none | 11.2%, -34% |
| $10M daily trading | 69% | $100,534 / $92,812 / 55% | $99,431 / $83,346 / 48% | 326, -0.3% / 485, -1.6% (-2.2) | -3.1%, -68% |
| $5M daily trading | 75% | $100,803 / $92,534 / 55% | $98,414 / $82,174 / 46% | 370, -0.4% / 516, -1.8% (-2.4) | -4.5%, -79% |
| $2M daily trading | 82% | $99,834 / $88,596 / 49% | $96,859 / $79,084 / 37% | 417, -1.1% / 549, -2.4% (-3.1) | -12.9%, -89% |
| $50M daily trading | 39% | $102,125 / $93,648 / 68% | $101,912 / $89,757 / 59% | 177, +0.7% / 285, -1.5% (-1.8) | 3.7%, -44% |
| Company under $300M | 1% | $102,469 / $95,983 / 74% | $102,727 / $94,811 / 70% | 3, +7.5% / 7, -15.5% | 10.2%, -28% |
| $300M to $2B | 13% | $102,153 / $95,825 / 72% | $103,046 / $94,578 / 74% | 51, +0.2% / 98, -0.1% | 10.3%, -33% |
| Over $2B | 36% | $101,645 / $92,940 / 64% | $102,369 / $91,712 / 65% | 178, -0.2% / 246, -0.8% (-1.1) | 5.2%, -40% |
| Under $2B, $2M daily trading | 53% | $99,583 / $88,770 / 47% | $99,356 / $87,417 / 49% | 265, -1.9% / 360, -1.5% (-1.6) | -1.9%, -56% |
| CEO or CFO among 3+ insiders | 39% | $101,941 / $95,325 / 66% | $101,034 / $92,527 / 58% | 167, +1.0% (1.3) / 287, -1.4% (-1.8) | 4.9%, -41% |
| CEO or CFO among 3+, over $2B | 23% | $101,801 / $94,985 / 70% | $102,599 / $92,888 / 70% | 117, +0.1% / 157, -1.4% (-1.7) | 4.7%, -47% |
| W3 combination: 2+ incl. CEO or CFO, under $2B, $1M+ | 11% | $101,535 / $95,651 / 68% | $103,059 / $96,696 / 73% | 45, +0.1% / 86, +0.9% (0.4) | 10.1%, -39% |
| 2+ CEO/CFO buyers, $250K+ | 28% | $101,776 / $95,893 / 66% | $103,174 / $92,930 / 68% | 122, +0.3% / 201, -0.6% (-0.7) | 9.3%, -33% |
| Rank by dollars bought / market value | 57% | $101,794 / $92,320 / 61% | $100,471 / $89,289 / 54% | 261, +0.0% / 411, -1.3% (-1.9) | 1.0%, -40% |
| Dollars bought over 0.1% of market value | 25% | $102,081 / $93,069 / 67% | $101,724 / $93,023 / 62% | 117, +0.0% / 175, -1.5% (-1.2) | 5.4%, -34% |
| Dollars bought over 0.5% of market value | 14% | $101,910 / $94,551 / 67% | $102,127 / $92,792 / 65% | 64, -1.1% / 101, -2.9% (-1.8) | 6.7%, -38% |
| Ignore 10% owners (funds) | 48% | $102,481 / $94,739 / 70% | $101,207 / $88,317 / 58% | 212, +1.1% (1.7) / 353, -1.2% (-1.7) | 4.6%, -44% |
| Price floor $10 (instead of $5) | 55% | $101,631 / $92,797 / 63% | $100,102 / $88,213 / 51% | 249, +0.2% / 397, -1.6% (-2.2) | 1.7%, -45% |
| $10 floor and $50M daily trading | 38% | $102,086 / $93,750 / 68% | $101,596 / $89,930 / 59% | 173, +0.5% / 276, -1.6% (-1.9) | 4.2%, -42% |
| Per-stock cap 6.25% (half size, rest SPY) | 29% | $102,005 / $95,089 / 67% | $101,894 / $92,021 / 61% | same picks | 6.3%, -34% |
| Cap 5% on companies under $2B or unknown size | 41% | $101,729 / $93,394 / 62% | $101,851 / $92,782 / 58% | same picks | 4.3%, -36% |
| 15% stop / no stop | 57% | $101,538 / 60% ; $101,266 / 60% | $99,929 / 50% ; $100,490 / 53% | same picks | 0.4%, -48% ; -0.4%, -49% |
| (check) Current, Alpaca-priced stocks left out | 23% | $102,584 / $94,304 / 72% | $102,530 / $92,774 / 66% | 98, +1.2% / 171, -0.5% | 6.8%, -40% |

No rule beats the S&P 500 in both periods. Gains over the current rule come with less money in picks: every rule
that beats it out of sample by more than $500 holds 1% to 39% in picks instead of 57%, and the closest to SPY
(under $300M, $300M to $2B, the W3 combination, 2+ CEO/CFO) hold 1% to 28%. Nothing was adopted, so no new overlap
check was needed; the current rule now holds less SPY than before, so its overlap with Cautious (which W3 found
only through SPY) can only be lower.

## What the current rule picks now (2014 onward, 672 monthly picks of 455 stocks)
| Company size | 2014-19 Yahoo / Alpaca | 2020+ Yahoo / Alpaca | Next month vs SPY 2014-19 / 2020+ |
|---|---|---|---|
| Under $300M | 3 / 0 | 0 / 6 | +7.5% / -14.0% |
| $300M to $2B | 11 / 33 | 19 / 53 | -0.1% / -1.1% |
| Over $2B | 44 / 109 | 68 / 133 | -0.8% / -0.4% |
| No market value | 24 / 37 | 42 / 90 | +1.6% / -3.0% |
| All | 82 / 179 | 129 / 282 | +0.0% / -1.5% |

- Picks kept by the trading filter: $20M (today) 261 / 411; $10M 326 / 485; $5M 370 / 516; $2M 417 / 549;
  $50M 177 / 285. Every step down adds picks that do worse, and the bot's worst drop grows from -45% to -89%.
- Two thirds of today's picks are Alpaca-priced. They are mostly **not** small or gone-private companies: 70% of
  them are over $300M, many over $2B, and many are still listed. Yahoo's earlier download simply missed them.
  Since 2020 the Alpaca-priced picks did -2.0% a month vs SPY (282), the Yahoo ones -0.5% (129).
- No pick stopped trading inside its holding month (0 of 672), so gone-private and delisted endings are not
  what changed the result.
- So the survivorship guess was only partly right: the fuller data adds the names Yahoo had dropped, and those
  did worse, but they are mainly mid and large companies, not tiny ones. The under-$300M bucket is still tiny
  (9 picks) because almost no small company trades $20M a day.

## Where the -45% drop comes from
The full run peaks in Sep 2021 ($188,030) and bottoms in Dec 2026 ($103,468) while SPY rose 54%: a long slide,
not a crash (2022 -32.5%, 2024 -8%, 2025 -10.6%, 2026 -10.5%). In that span the insider picks lost $220,074 (realized,
218 stocks), SPY made $23,327. The 10 worst stocks lost $153,371 of it, and 46 exits at the 25% stop lost $190,390.
The worst were a mix: recent IPOs and growth names bought alongside venture funds in 2021 to 2022, and a few tiny
companies with repeated reverse splits. Alpaca-priced stocks lost $154,473 of it, Yahoo-priced $65,601.

Fixes tried: a $10 price floor changes nothing (-45%); a $50M liquidity floor -44%; a 5% cap on small or
unknown-size companies -36%; half-size picks -34%; a tighter 15% stop is worse (-48%), no stop worse (-49%).
The caps soften the drop only by holding more SPY, and none of them reaches SPY's results.

## Data checks on the picked names (1,113 stocks picked by any rule)
- No zero or negative prices, no high below low.
- One-day moves of 50%+ appear in 419 picked stocks (335 Alpaca, 84 Yahoo), mostly real (biotech news, bank
  failures in 2023, COVID). Only 1 of the current rule's 672 pick-months has a one-day move over 50% inside the
  holding month (PACW, May 2023, real), and none has a split-shaped jump inside a holding month.
- Price paid in the filings vs our close on the filing day: within 15% for 74% of Alpaca-priced picks and 75%
  of Yahoo ones, so Alpaca prices agree with the filings as well as Yahoo's. The misses are the same kinds for
  both: filings with a typo in the price box, splits after the filing, and IPO-day purchases at the IPO price
  (insiders and funds buying shares in the IPO are reported as purchases; the stock then trades well above it).
  Of the current rule's 672 pick-months, 145 (22%) are stocks with under 4 months of price history, and 64 of the 83
  picks where the price paid is 15% to 50% below our close are such new listings. Their next month vs SPY: +1.6%
  (56) in 2014 to 2019, -2.3% (89) since 2020, so leaving them out is a question for a separate test, not this one.
- **Problem found: 14 Alpaca-priced files join two companies that used the same ticker** (a gap of 2 months to
  10 years in the dates: AMRH, HCIC, HSDT, JAN, JONE, KALA, LIFE, NIQ, NP, REED, RVI, SDC, TGE, ZINC). SDC, for
  example, ends at $0.075 in Oct 2023 and restarts at $24.93 in Nov 2026. Three of them (NIQ, SDC, TGE) were
  picked by the current rule, each inside one company's stretch, so the returns used are right; but a holding
  across the gap would show a fake jump, and the older stretch can carry the newer company's split adjustment
  (TGE shows $336 in 2020). Fix in the data job: keep only the stretch that contains the ticker's filings
  (backlog).

## Noise
24 full-bot rules (23 plus the Alpaca check) and about 12 pick-study cuts were tried. Gains over the current rule
out of sample go up to $2,803, but each such rule still trails SPY in at least one period, and they gain by
holding less of the picks. The only cut with a t-value near 2 is the current rule's own picks since 2020, and it
is negative: -1.5% a month, t -2.2 on 411 picks. "Ignore 10% owners" and "CEO or CFO among 3+" are ahead of SPY in
2014 to 2019 (t 1.7 and 1.3) and behind it since 2020 (t -1.7 and -1.8): the same flip W2 and W3 saw.

## Conclusion
**No change.** With prices for almost every cluster stock, no Whale Watcher rule beats both the current rule and
the S&P 500 in both periods, so nothing qualifies under the rule for adopting a change. The fuller data makes the
current rule look worse, not better: its picks trailed SPY by 1.5% a month since 2020 on 411 picks, and lowering
the trading filter to take in more small companies makes it worse at every step. The edge academic studies find
in small companies does not show up here once their prices are in. The bot keeps its rule because it is the
honest test of "follow the insiders"; the rules that score better are mostly an S&P 500 fund with a few picks.

What changes for the live bot without any setting change: more cluster stocks now have prices, so in past markets
it held insider picks with about 57% of its money instead of about 23%, and will more often hold several picks.
That makes Season 1 a bigger test of the insider idea, with more risk than before (worst drop -45% vs -34% for SPY).

Next: fix the joined-ticker files in the data job; then the honest remaining question is whether to change what
counts as a whale cluster (for example leave out IPO-day purchases, which are not open-market buys), tested
in-sample first. No further size or title cuts: three rounds have tried them.
