# Research plan (Dec 21, 2026 to Jan 3, 2027)

One topic per nightly session. Each produces `research/NN-topic.md`.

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

- [ ] 01 Options convexity: rolling OTM calls on the momentum leader (moneyness, DTE, roll rules). Needs options support in the backtest Sim (see BACKLOG).
- [ ] 02 Goal-seeking sizing: bold play, CPPI/ratchet, lock-in thresholds
- [ ] 03 Short-term mean reversion on leveraged ETFs (RSI(2), IBS, Connors)
- [ ] 04 Time-series vs cross-sectional momentum; volatility-managed momentum
- [ ] 05 Regime detection: VIX term structure, breadth, trend ensembles
- [ ] 06 Calendar and event effects: overnight drift, turn of month, pre-FOMC drift, earnings drift
- [ ] 07 Crypto trend and weekend effects
- [ ] 08 Leveraged-ETF volatility decay: when holding 3x is rational
- [ ] 09 Ensembles and meta-allocation; Kelly fractions
- [ ] 10 Tax-aware execution: lot selection, wash-sale avoidance, loss harvesting
- [ ] 11 Walk-forward selection of Season 1 configs; freeze Jan 2
- [ ] 12 Dress rehearsal checklist Jan 3; confirm reset to $100,000 for Jan 4
