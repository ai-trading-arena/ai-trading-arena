---
name: arena-backtest
description: How to run and compare AI Trading Arena backtests fairly (in-sample vs out-of-sample, after tax, vs the S&P 500 benchmark).
---

# Backtesting

- Quick local run: `python -m arena.backtest <competitor...> --no-save` prints hit/lose-half/median per competitor. Local runs use the default tax profile (no secret), fine for comparing variants.
- Compare a variant: temporarily point a competitor in `config/seasons/season-1.json` at the variant's params, or call `arena.backtest.Sim(panel, params)` and `windows(...)` directly in a short script (use `since=` for out-of-sample).
- In-sample: windows starting 2014-2019. Out-of-sample: 2020 onward. Prefer the variant that wins out-of-sample with fewer knobs.
- Always report against `sp500` (buy and hold).
- Official numbers (generic tax setting in `config/arena.json`, the same as everything public): dispatch `nightly.yml`; it rewrites `data/backtest/results.json` on `main`. The `TAX_PROFILE` secret is never passed to any workflow (owner decision, Dec 20); don't wire it in.
- Never tune on the full sample and report the same sample as evidence.
