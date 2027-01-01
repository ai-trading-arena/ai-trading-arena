---
name: arena-safe-change
description: Prove a change to the AI Trading Arena didn't break or alter what it shouldn't (refactors, cleanups, site or engine changes, merging an agent's branch), then ship it all-or-nothing. Use before pushing any change that touches the website, the site build or shared code, and whenever the owner asks to "double check" changes.
---

# Safe change (owner, Dec 29: "Double check all your changes ... make sure it's all still in great shape")

The Dec 29 cleanup used this method; it caught three breakages before any push (a name clash that blanked the
site, a leftover click handler, a stale test). The Dec 28 slip it guards against: a push went out with the website
check failing because a hand-built `a && b && c` chain was split by a heredoc.

## 1. Decide what "unchanged" means for this change
- **Pure refactor or cleanup:** pages pixel-identical, site data byte-identical (ignoring build timestamps), table
  markup identical. Anything else is a bug until explained.
- **Intended change:** write down what should differ (which tab, which field) before looking; every other
  difference is a bug.

## 2. Baseline first, on unchanged code
```
git stash            # or work on a clean checkout of origin/main
python scripts/site_snapshot.py take <scratch>/before      # fresh copy of the data branch, frozen clock
git stash pop
```
`take` builds the site from the data branch with this checkout's code and records 20 full-page screenshots (5 tabs,
phone and desktop, light and dark), every site JSON file, the HTML of every table with folded sections opened, and
page errors. Reuse one data-branch copy for both sides (`--store <dir>`) so the data can't move between them.

## 3. Change in small steps, compare after each
```
python scripts/site_snapshot.py take <scratch>/after --store <same copy>
python scripts/site_snapshot.py compare <scratch>/before <scratch>/after
```
- One commit per logical step, so a bad step is easy to find and revert.
- A shot that differs by a few hundred pixels or less is reported as noise (dotted underlines jitter); crop and look
  at anything you are unsure of, or take again: real changes reproduce, jitter doesn't.
- JS changes: `node --check` every changed file first. Check imports for name clashes with local functions (Dec 29:
  importing `table` into a file that had its own `table()` blanked the whole site).
- Removing code: grep every file that could reference it, `dashboard/app.js` and `index.html` included, not only
  `dashboard/js/`.
- Things the screenshots don't open (pop-ups, a bot's detail, "Show older days"): exercise them in a Playwright step
  or say plainly that they weren't checked.
- Python engine/site changes: the site JSON must stay byte-identical unless the change is meant to alter it.
- Trading logic (broker, strategies' decisions, taxes, the live tick, the cup scorer): not for a cleanup. If such a
  change is wanted, it needs its own backtest or replay and, during a season, the owner.

## 4. Ship all-or-nothing
Commit, then `bash scripts/ship.sh`. It runs the full test suite, the website check, the security check, the season
freeze and the League roster check, rebases onto origin/main, reruns the tests if main moved, and pushes; any failure
stops it and nothing is pushed. Never hand-write the chain. If the rebase stops on a conflict (usually
reports/CHANGELOG.md), keep both sides, `git rebase --continue`, and run ship.sh again.

## 5. After the push
Watch CI to green and the `live` branch moving to the new commit, then look at the live site itself (fetch
`data/summary.json` and screenshot the views the change touches; docs/MAP.md "Done means seen live"). Report what changed, how it was checked (counts:
shots identical, JSON identical), what wasn't checked, and anything skipped and why.

## Merging an agent's branch
Agents work in worktrees and don't push. Before merging: read its report, then `git merge` its commit, resolve
conflicts by keeping both sides of changelog lines, and run steps 3 to 5 on the merged tree (a branch's own green
tests don't cover what landed on main since it started). Park unmerged work as a `parked/<topic>` branch on origin so
an ephemeral container can't lose it; workflows only run on main.
