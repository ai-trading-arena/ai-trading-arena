# AI Trading Arena

A simulated trading competition between AI-designed bots. Each bot gets **$100,000 of pretend money**,
trades real stocks, ETFs, options, crypto and prediction markets at real market prices with realistic fees, margin and taxes, and
races toward its own goal. Every bot has to beat the boring option: buying the S&P 500 and holding it.

**Live scoreboard:** https://ai-trading-arena.github.io/ai-trading-arena/

> Pretend money. Not investment advice. No real orders are ever placed: the code can only read
> market data, and every brokerage trading address is blocked and checked by tests on every change.

## How it works

- **Code trades, Claude thinks.** Plain Python runs every 15 minutes in GitHub Actions: it reads prices,
  checks stops and margin, and makes the trades each strategy calls for (most bots once a day). Claude researches strategies, tunes and reworks each
  bot inside its own charter, decides Claude's Pick nightly, and writes the daily report; season rules, fees,
  taxes and scoring change only with the owner's approval.
- **Honest scoring.** Fills pay the spread, slippage and fees; taxes are computed lot by lot; the score is
  the value after tax at the final bell. New bots join only after a fair backtest (2014 to 2019 to build,
  2020 onward to check). What each bot does today is on its page on the scoreboard.

## Docs

- [Architecture and design](docs/ARCHITECTURE.md)
- [The League: how family and friends play](docs/FAMILY.md)
- [Run your own arena](docs/RUN_YOUR_OWN.md)
- [Runbook: when something goes wrong](docs/RUNBOOK.md)
- [Dashboard design guide](docs/DESIGN.md)
- [The Saturday family card](docs/FAMILY_CARD.md)
- [Security](SECURITY.md)
- [Research plan](research/PLAN.md) and [backlog](research/BACKLOG.md)

## For developers

```bash
pip install --require-hashes -r requirements-dev.lock
python -m pytest -q
python -m arena.backtest --no-save
```
