# 19 Crystal Ball: total money at risk, and a backtest that bets far smaller than live (Dec 28, 2026)

Why: over the Dec 26 to 28 weekend Crystal Ball's settled bets lost about $118,000 in practice, nearly all on NFL
games, and the account fell from about $165,000 to $73,841. Each bet stayed under its 25% limit for one game, but
several big bets were riding at once and lost together.

Rule tested (new optional setting `max_open_share` in config/prediction_markets.json `strategy`, off unless set):
the money in all open bets together stays under that share of the account.

Result in the backtest: no difference at any level (75%, 50%, 35%): the same six 4-month windows, profit in all six,
median $125,640, goal never reached. The cap never binds, because the backtest never has much money riding.

The real finding is the gap between the backtest and live:

| | Bets | Median stake | 90th percentile | Largest |
|---|---|---|---|---|
| Backtest, Aug 15 to Dec 21, 2026 | 249 | $245 | $819 | $22,824 |
| Live practice, Dec 21 to 28 | 53 | $4,853 | $16,752 | $37,104 |

Live stakes are about 20 times bigger. Both use the same rule (at most 10% of a market's 24-hour volume), but the
backtest reads the volume of each market's daily history row, which is far smaller than the live 24-hour volume
the tick sees, so the backtest bets in pennies while the live bot bets in thousands. Its backtest results (profit
in every window, no lost-half windows) describe a much more cautious bot than the one trading, and the Season 1
preview's odds for Crystal Ball inherit that.

Verdict: no change to the bot tonight (backtest first; this backtest can't test it). Next: make the backtest size
bets the way live does (backlog), then re-test an exposure cap with stakes that look like live, before Jan 4 if
possible.
