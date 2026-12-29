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

## Update, Dec 29: the cause is market coverage, not volume units

A probe run in Actions showed Kalshi's daily candle volumes are fine (each market's candles add up to about its
lifetime volume). The real gap: the history holds none of the markets Crystal Ball bets on live. It has no NFL
spread, game or total markets, no college football or NBA game markets, and is mostly weather, awards, golf and
gas prices. The download walks Kalshi's series in the API's order and stops at its time budget before reaching
them. Those markets trade far less, so the 10%-of-volume rule kept every backtest bet tiny.

Fix: scripts/fetch_kalshi.py now visits the series the bot actually bets on first (PRIORITY_SERIES). The next full
download adds them to the history; then the backtest, its published odds and the Season 1 preview can be re-run.

## Re-run on the fixed history (Dec 29, afternoon)

The new download (161,528 rows, Aug 15 to Dec 29) now has the sports markets: 653 NFL spread markets, 206 NFL game,
546 NFL total, 614 college football game and 652 NBA game markets. Backtest stakes rose from a median of $245 to
$652 (90th percentile $5,720, largest $28,339); live practice is still bigger (median $4,853), because the live bot
decides during the day on a rolling 24-hour volume that peaks around game time, while the backtest uses each day's
closing candle.

Seven 4-month windows (91 days, starting weekly):

| Total-exposure cap | Goal | Made money | Median | Bad case (p10) | Worst | Best |
|---|---|---|---|---|---|---|
| None (current) | 0% | 7 of 7 | $121,823 | $110,260 | $101,117 | $139,020 |
| 75% | 0% | 7 of 7 | $124,159 | $110,260 | $101,117 | $141,240 |
| 50% | 0% | 7 of 7 | $116,893 | $104,472 | $101,980 | $135,974 |
| 35% | 0% | 7 of 7 | $133,983 | $115,622 | $109,679 | $158,872 |

Verdict: still no change. Seven overlapping windows from four and a half months of history are too few to choose a
cap (the rows don't even move in one direction), and the backtest still bets smaller than live. The history now
grows with every monthly download; re-test once it covers a full NFL season, and before then treat Crystal Ball's
published odds as optimistic.
