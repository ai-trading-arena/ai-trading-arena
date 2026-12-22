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
7. Update the words users read for that bot (checklist below), in the same commit, whatever the verdict.
8. Tick the topic in `research/PLAN.md`, commit, push.

## Update the words users read (same commit as the strategy change)
A strategy change (tuning, a new engine, a fix that changes trades, or research that ends in "no change") is not
done until everything visitors read about that bot says what it does now. In the same commit:
- [ ] `config/personalities.json`: the bot's `strategy` (how it trades today, shown on its profile and the About
      tab) and `bio` (cards and the family card).
- [ ] `reports/bot_notes.json`: `thoughts` (how it's doing vs its goal and the S&P 500), `testing_next` (what is
      next; drop anything already done), `updated` = today. Also after research that changed nothing.
- [ ] `reports/changes.json`: append `{date, bot, what, why}` (plain words, kid friendly).
- [ ] `config/charters.json` `core` and `may_use`: only when the owner changed the charter itself.
- [ ] Dashboard wording that names the bot: `dashboard/js/bots.js` (`LEARN_BY_BOT`, `SETTING_NAMES` for a new
      setting, the Moonshot options box), `dashboard/js/learn.js` (`LESSONS`, quiz), `dashboard/js/predictions.js`
      (Crystal Ball), `dashboard/js/leaderboard.js` (`oddsBar`), `dashboard/js/ui.js` (`REASONS`, `why()`),
      `dashboard/index.html` (About tab), and `arena/site.py` if a new setting should show on the profile.
- [ ] Docs: the competitor table in `docs/ARCHITECTURE.md`, and `README.md` if it describes the bot.
- [ ] No backtest dollar figures or percentages in these texts unless pulled from data (they change nightly; the
      Bots tab shows them from `data/backtest/results.json`). A setting's number in the text must match the setting.
- [ ] `python -m pytest -q tests/test_strategy_text.py` passes, and the bot's profile looks right at phone width
      (`CHROMIUM_PATH=... python scripts/ui_smoke.py`). No em dashes.
