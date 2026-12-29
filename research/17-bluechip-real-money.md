# 17. Blue Chip: a bot built for real-money rules (Dec 28, owner request)

## Why
The rival arenas proposed a 10-point cup for Season 1 (owner reviewing). Its biggest prize, the Real-Money Cup
(3 points), only counts bots with no borrowing, no leveraged or inverse funds, no options, shorts or prediction
markets and at most 25% in any one stock, and it ranks them by after-tax return divided by the worst drop (at least
5%), among bots that beat the S&P 500. None of our seven bots qualifies: Cautious uses some margin, and run at 1.0x it
beat the S&P 500 in only 35% of past windows with a ratio of 0.48 (the S&P 500 itself scores about 0.55).

## What was tested
Momentum engine with two new optional settings (`max_weight` per holding, `cash_to_bil`), max_gross 1.0, scored on
the cup's own terms over the 63-trading-day windows: share of windows beating the S&P 500 after tax, and the median
ratio in the windows where it did. Built on 2014-2019, checked on 2020 onward.

| Variant | Beat S&P (2014-19) | Ratio when beating | Beat S&P (2020+) | Ratio when beating | Worst window (2020+) |
|---|---|---|---|---|---|
| S&P 500, buy and hold | | | | | $77,177 |
| S&P 500 with a 200-day trend exit | 13% | -0.48 | 24% | 0.07 | $82,847 |
| Cautious at 1.0x | 42% | (0.42 all windows) | 29% | (0.45 all windows) | $90,497 |
| Quality stocks, top 4-5, low vol target (0.15-0.22) | 44-54% | 0.23-0.50 (all) | 42-50% | 0.36-0.55 (all) | $87,730-93,538 |
| Quality stocks, top 3, fully invested | 55% | 0.78 | 50% | 0.79 | $88,311 |
| **Quality stocks, top 6, fully invested (chosen)** | **55%** | **0.95** | **57%** | **1.08** | **$88,278** |
| Quality + QQQ/SMH/XLK, top 4 | 55-56% | 0.88-0.93 | 57-58% | 0.96-0.99 | $84,527-85,233 |
| Tech and sector funds only, top 3-6 | 32-38% | 0.30-0.42 | 41-51% | 0.62-0.78 | $84,419-87,213 |

Quality list: KO, MCD, COST, MSFT, AAPL, GOOGL, TMO, GILD, REGN, VRTX, NVO, AVGO, AMZN. Risk-off: the strongest of
XLU, XLV, GLD, TLT, BIL when the market's trend (QQQ above its 150-day line and SPY near its 200-day) breaks.

## Verdict: adopt top 6, fully invested
The low-vol-target versions kept too much in T-bills and lagged in rising markets. Fully invested, six holdings
(about 17% each, under the 25% cap) held up in both periods with the fewest knobs; adding tech funds was about as
good but drops further in a bad window. It is a new family (quality stocks with a market safety net), distinct from
every other bot (`arena.overlap`: no pair above 50%). Joins the practice run Dec 28 and Season 1 on Jan 4.
