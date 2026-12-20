# Research plan (Dec 21, 2026 to Jan 3, 2027)

One topic per nightly session. Each produces `research/NN-topic.md`.

- [ ] W1 **Whale bot (owner request, Dec 20): insider buying clusters (SEC Form 4).** Do this first.
  - Data: `insider-data` release, built by `.github/workflows/insiders.yml` (needs the `SEC_CONTACT` secret).
    Download with `gh api repos/{owner}/{repo}/releases/tags/insider-data` and the asset URLs; extract to `data/insiders/` (git-ignored).
  - Signal (start simple): on each day, using filings with FILING_DATE <= t-1 only, score stocks by distinct insiders
    buying in the last 30 days and total $ bought; require 2+ insiders and $1M+; skip price < $5 or 20-day
    dollar volume < $20M. Hold the top 5 to 10 equally weighted for about 3 months, refresh monthly.
  - Compare against the S&P 500 in the standard 63-day windows, in-sample 2014 to 2019, out-of-sample 2020 on.
    Survivorship note: prices exist only for stocks still on Yahoo; delisted names are missing, which flatters results.
  - Live: the quarterly SEC data sets lag; for the season, read new Form 4 filings daily from EDGAR's daily index.
  - If it holds up out of sample, add competitor "whale" (name "Whale Watcher", goal set with the owner) to
    `config/seasons/season-1.json` and `rehearsal.json` before the Jan 2 freeze. Owner must approve the lineup change.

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
