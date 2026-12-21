# 01 Moonshot: options convexity, Dec 21

Engine: Moonshot's momentum book, with a slice in call options on its momentum leader (stocks and funds with listed
options; never crypto). Options are bought on roll days only, held, and rolled 7 days before expiry. Backtest
prices options with Black-Scholes using realized volatility (x1.1) plus a bid/ask spread and the option fee schedule;
expiry settles at intrinsic value. A bug found while testing (the rebalancer ignored held options and re-bought them
daily) was fixed in arena/broker.py with a regression test.

Goal $1,000,000 (10x in 63 trading days). Chosen on 2014-2019, checked on 2020+.

| Version | 2014-19 hit / 2x+ / lost half | 2020+ hit / 2x+ / lost half | Best window |
|---|---|---|---|
| No options (old) | 0% / 3.8% / 7% | 0% / 9.5% / 17% | $450,398 |
| 15% in at-the-money calls, 30 days | 0% / 6.2% / 10% | 0.3% / 11.8% / 19% | $1.76M |
| 35% ATM, 30 days | 0% / 7.3% / 27% | 0.3% / 13.6% / 27% | $3.93M |
| **60% in calls 15% out of the money, 30 days (chosen)** | **1.5% / 7.7% / 65%** | **0.6% / 14.5% / 52%** | $1.45M |
| (12 options versions tested) | | | |

Verdict: adopt the version with the best in-sample goal odds, per Moonshot's charter (bold play) and the owner's
acceptance of ruin. It is the first version of any bot to reach $1M in a backtest. Caveats: model prices, not real
option-chain quotes (live chains are next), and survivorship in the momentum pool.
