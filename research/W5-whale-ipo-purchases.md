# W5 Whale Watcher: leave out IPO-day purchases (Dec 27, 2026)

Why: insiders and funds that get shares in a company's IPO are reported as purchases at the offer price, often
15% to 50% below where the stock first closed. Those are allocations, not decisions to buy in the market, but they
can make a new listing look like an insider cluster. In the fuller data about a fifth of the current rule's monthly
picks were stocks listed under four months (backlog, Dec 24).

Rule tested (new optional setting `skip_ipo_days`, off unless set): a filing dated within that many days of the
stock's first price in the history does not count toward a cluster. Everything else is the current rule (3+
insiders, $1M+ in 30 days, price $5+, $20M+ a day traded, top 8, monthly refresh, 25% stop).

Method: same as W2 to W4. Three-month windows every week, $100,000, fees, spreads and generic tax; windows starting
2014 to 2019 to choose, 2020 on to check. Columns: median after tax / share of windows with a profit / bad case
(10th percentile). Bar: beat both the current rule and the S&P 500 in both periods by more than noise.

| Version | 2014-2019 | 2020 on |
|---|---|---|
| S&P 500 (buy and hold) | $102,720 / 76% / $96,157 | $103,770 / 74% / $94,491 |
| Current rule | $101,531 / 62% / $92,856 | $100,395 / 52% / $88,506 |
| Skip filings within 10 days of listing | $101,376 / 58% / $92,166 | $100,403 / 53% / $89,929 |
| Within 30 days | $101,376 / 58% / $92,166 | $100,263 / 52% / $89,929 |
| Within 120 days | $101,436 / 58% / $91,495 | $100,887 / 55% / $89,536 |

What it means: dropping IPO allocations makes almost no difference. The 2020-on bad case improves a little, the
2014-2019 share of profitable windows drops, and no version comes close to the S&P 500. The earlier hint (IPO-stock
picks did better before 2020 and worse after) was too small a sample to act on.

Verdict: reject. The setting stays in the code, off; Whale Watcher keeps its rule. Survivorship note as in W2: only
stocks with a price history are tested, so delisted names are missing.
