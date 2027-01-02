# Research plan (Dec 21, 2026 to Jan 3, 2027)

Goal of the research phase (owner, Dec 20): give **every bot its own solid starting strategy**, built from its
charter in `config/charters.json`, so no two bots run the same approach. One topic per nightly session, in order.
Each produces `research/NN-topic.md` and, if it holds up out of sample, becomes that bot's strategy (no approval
needed). From Jan 4 each bot evolves from its starting point inside its charter.

Since Dec 21 each rule-based bot has its own engine. Research notes are numbered from 14 on from now (01 to 13 are
taken, and some note numbers differ from the topic numbers below).

| Night | Bot | Topic |
|---|---|---|
| Dec 21 | Cautious | 09 Volatility-targeted diversified allocation (stocks, bonds, gold, T-bills), risk parity vs fixed mixes; banks the goal. New engine. First because Steady and Cautious overlap 79% (research/overlap-2026-12-21.md). |
| Dec 22 | Steady | 05 Regime detection and exits for Steady's momentum engine (a broad time-series trend test never reached $125,000, see research/09). Keep it distinct from Cautious. |
| Dec 23 | Aggressive | 03 Swing trading on leveraged ETFs: buy sharp pullbacks in uptrends (RSI(2), IBS, Connors), hold days not weeks. New engine (also separates it from Moonshot). |
| Dec 24 | Moonshot | 01 Options convexity: options in the backtest Sim (Black-Scholes model in arena/options.py), rolling OTM calls on momentum leaders; moneyness, DTE, roll grid. |
| Dec 25 | Moonshot | 02 Bold-play sizing with options: how much premium to risk vs distance to goal and days left. |
| Dec 26 | Steady | 05 Regime detection for the trend engine: VIX term structure, breadth, trend ensembles. |
| Dec 27 | Aggressive | 08 Leveraged-ETF volatility decay: when holding 3x is rational; exit rules for the swing engine. |
| Dec 28 | Cautious | 06 + 10 Calendar and event tilts (turn of month, pre-FOMC) and tax-aware execution (lots, wash sales, harvesting). |
| Dec 29 | Moonshot | 07 Crypto trend and weekend effects as a sleeve. |
| Dec 30 | Whale Watcher | Done early (W2, Dec 22: no change). Free slot: Whale Watcher data upgrade (officer titles, market cap) if time. |
| Dec 31 | Crystal Ball | CB1 review: read its backtest (kalshi-data), tune price band, stake caps and market mix. |
| Jan 1 | All | Done Jan 1 (research/11-walk-forward-2027-01-01.md: no changes; Tempo leans on recent years, HODL My Beer is lumpy, overlap distinct). 11 Walk-forward check of every bot's chosen version; `arena.overlap` on backtest targets; freeze Jan 2. |
| Jan 2-3 | All | 12 Dress rehearsal; confirm everything resets to $100,000 for Jan 4. |

## Checklist (tick as done)

- [x] 09 Cautious (done Dec 21, research/09-cautious-risk-parity.md): Volatility-targeted diversified allocation (stocks, bonds, gold, T-bills), risk parity vs fixed mixes; banks the goal
- [x] 04 Steady: Time-series trend following across stock, sector, bond and gold ETFs; volatility-managed sizing (tested Dec 21 inside research/09: rejected, Steady keeps momentum)
- [x] 03 Aggressive: Swing trading on leveraged ETFs (done Dec 21, research/03-aggressive-swing.md)
- [x] 01 Moonshot: Options convexity (done Dec 21, research/01-moonshot-options.md)
- [x] 02 Moonshot: Bold-play sizing with options (done Dec 21, research/02-moonshot-bold-sizing.md)
- [x] 05 Steady: Regime detection for the trend engine (Dec 21, no change kept; research/05-steady-regime.md)
- [x] 08 Aggressive: Leveraged-ETF volatility decay (done early, Dec 21: research/08-aggressive-goal-reach.md tested holding a 3x fund while waiting for a dip; no change)
- [x] 06 Cautious: + 10 Calendar and event tilts (turn of month, pre-FOMC) and tax-aware execution (lots, wash sales, harvesting) (Dec 22: turn of month rejected, research/06-cautious-turn-of-month.md; tax-aware execution moved to the backlog)
- [x] 07 Moonshot: Crypto trend and weekend effects as a sleeve (Dec 23: sleeve rejected, weekend effect not testable on trading-day data; research/07-moonshot-crypto-sleeve.md)
- [x] W1 Whale Watcher: follow-ups (done early, Dec 22: research/W2-whale-watcher-signals.md, no change; the data upgrade followed in research/W3-whale-watcher-titles-size.md)
- [x] CB1 Crystal Ball: review (done early, Dec 22: research/12-crystal-ball-stakes.md, no change; research/13-crystal-ball-one-game.md, one bet per game adopted)
- [ ] 11 All: Walk-forward check of every bot's chosen version; `arena.overlap` on backtest targets; freeze Jan 2
- [ ] 12 All: Dress rehearsal; confirm everything resets to $100,000 for Jan 4

## Done

- [x] W1 **Whale bot (owner request, Dec 20): insider buying clusters (SEC Form 4).** Built and backtested Dec 20: see `research/W1-whale-watcher.md`. Live and in Season 1.
  - Data: `insider-data` release, built by `.github/workflows/insiders.yml` (needs the `SEC_CONTACT` secret).
    First build (Dec 20): 209,019 purchase filings (2013-01 to 2026-03), 3,314 whale-cluster stocks, prices for
    only 769 of them. Two gaps to fix first: (1) quarters 2026q2 to q3 came back missing; check whether SEC changed
    the file name pattern and fix `scripts/fetch_insiders.py`. (2) Yahoo returned prices for under a quarter of the
    stocks: retry in smaller batches with pauses, and record which are delisted (survivorship bias) in the write-up.
    Download with `gh api repos/{owner}/{repo}/releases/tags/insider-data` and the asset URLs; extract to `data/insiders/` (git-ignored).
  - Signal (start simple): on each day, using filings with FILING_DATE <= t-1 only, score stocks by distinct insiders
    buying in the last 30 days and total $ bought; require 2+ insiders and $1M+; skip price < $5 or 20-day
    dollar volume < $20M. Hold the top 5 to 10 equally weighted for about 3 months, refresh monthly.
  - Compare against the S&P 500 in the standard 63-day windows, in-sample 2014 to 2019, out-of-sample 2020 on.
    Survivorship note: prices exist only for stocks still on Yahoo; delisted names are missing, which flatters results.
  - Live: the quarterly SEC data sets lag; for the season, read new Form 4 filings daily from EDGAR's daily index.
  - **It joins Season 1 on Jan 4 win or lose** (owner, Dec 20: the point is to see how AI does against the goals).
    Ship a working version by Jan 2 even if the backtest is poor; report the results honestly. To go live, give
    "whale" a strategy in `config/strategies.json` and remove its `"pending"` line in `season-1.json` and `rehearsal.json`.
    Goal: none set yet (ask the owner; until then it races the S&P 500).
- [x] W2 **Crystal Ball: prediction-markets bot (owner request and approval, Dec 20).** Built Dec 20 (`arena/predict.py`, `arena/kalshi.py`, `arena/predict_backtest.py`, `scripts/fetch_kalshi.py`); live in the practice run. Backtest runs once the `kalshi-data` release exists. Analyst: check the first live days for data problems. $100,000, goal $500,000, kid friendly.
  - Rules live in `config/prediction_markets.json`: allowed categories, blocked title words, Kalshi fee formula,
    $1/$0 settlement, short-term tax, no margin. Never touch Alpaca or Kalshi order, balance or portfolio endpoints
    (the safety guard refuses them); every fill is simulated in our ledger.
  - Engine: add an `event` asset class to the broker (price 0.01 to 0.99, fees per the config, settlement on the
    resolved result, no wash-sale rules), live quotes from `data.alpaca.markets/v1/event_contracts/` in `arena/data.py`,
    results from Kalshi's public `/markets` data. Tests for fees, settlement and the category filter.
  - History: a fetch script like `scripts/fetch_insiders.py` that saves settled markets in the allowed categories
    (price candles and outcomes) to a release, run in Actions (Kalshi is not reachable from the Claude sandbox).
  - Strategy: goal-seeking bold play. With fair prices the best possible chance of 5x is about 20%; fees and the
    favorite-longshot bias cut it. Test: stake sizes, near-50/50 vs favorites, stop at goal, holding to settlement
    vs exiting early. Report P(goal), P(bust), median, all after fees and tax, against the S&P 500.
  - **It joins Season 1 on Jan 4 win or lose** (owner, Dec 20). Ship a working version by Jan 2; report results
    honestly. Go live by giving "crystal" a strategy and removing its `"pending"` line in both season files.
