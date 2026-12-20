---
name: arena-research
description: Research, implement and backtest one trading-algorithm family for the AI Trading Arena, then record the evidence. Use for the daily research topic.
---

# Research one topic

1. Find today's topic: the first unchecked line in `research/PLAN.md`. Each topic belongs to one bot's track: build
   that bot's own strategy family from its charter (`config/charters.json`), not a tweak of another bot's engine.
2. Learn: a few targeted web searches for the best-known evidence (papers, practitioner write-ups). Note sources. Skip if budget is tight; use what you know.
3. Implement as a strategy variant: new params block in `config/strategies.json` (e.g. `moonshot_options_v1`) and, if needed, code in `arena/strategies.py` or a new module. Keep the `decide/targets` contract; no look-ahead (signals from closes through t-1, fills at t open).
4. Evaluate with `arena-backtest`: in-sample windows 2014-2019 vs out-of-sample 2020+. Metrics: goal-hit rate, median after-tax, P(lose half), P(wipeout), and vs the S&P 500 benchmark.
5. Write `research/<NN>-<topic>.md`: idea, sources, what was tested, results table, verdict (adopt / maybe / reject) and why. Be honest about failures: they are the point of this experiment.
6. Promote the best version that held up out of sample as that bot's strategy (no approval needed, owner Dec 20).
   By Jan 2 every bot must run its own family; if a family is not ready, keep the current version and finish in season.
   Never touch the benchmark. Log it in `reports/CHANGELOG.md`.
7. Tick the topic in `research/PLAN.md`, commit, push.

## Keep the bot profiles current (dashboard Bots tab)
- Every strategy change: append `{date, bot, what, why}` to `reports/changes.json` (plain words, kid friendly).
- `reports/bot_notes.json`: refresh that bot's `thoughts` (how it's doing vs its goal and the S&P 500) and
  `testing_next` (what you'll test for it next), with `updated` = today. No em dashes.
