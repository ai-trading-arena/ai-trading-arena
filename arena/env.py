"""Every environment setting the arena reads, in one place (backlog A3, Dec 26).

Each entry: who sets it, what reads it, and what it does. tests/test_env.py fails if a module under arena/ or
scripts/ reads a setting that is not listed here, or if a listed one is no longer read anywhere, so this file stays
the one list. Secrets are marked; their values are never printed or logged.
"""
from __future__ import annotations

VARS: dict[str, dict] = {
    # --------------------------------------------------------------- where things live
    "STORE_DIR": {"set_by": "tick, nightly, family-card, pages and monitor workflows; local runs", "read_by": "arena/store.py and checks",
                  "does": "folder holding the data branch (live state, ledgers, run log, site JSON)"},
    "ARENA_ROSTER_FILE": {"set_by": "tests, scripts/dry_run.py", "read_by": "arena/season.py",
                          "does": "points every season's League roster at a scratch file (tests only)"},
    "ARENA_PANEL_CACHE": {"set_by": "local runs and tests (unset: default)", "read_by": "arena/data.py",
                          "does": "turns the price-panel cache in data/cache on or off"},
    "KALSHI_CACHE_DIR": {"set_by": "tick.yml (update and rollback steps), ci.yml", "read_by": "arena/live.py",
                         "does": "folder for the daily Kalshi series cache (kept out of the data branch)"},
    "SNAP_CLOCK": {"set_by": "local runs (skill arena-safe-change)", "read_by": "scripts/site_snapshot.py",
                   "does": "the frozen page clock for before/after snapshots (default 2026-12-29T06:00:00Z)"},
    "SNAP_NOISE_PX": {"set_by": "local runs (skill arena-safe-change)", "read_by": "scripts/site_snapshot.py",
                      "does": "pixels a screenshot may differ by and still count as rendering noise (default 300)"},
    "ARENA_WORKERS": {"set_by": "local runs", "read_by": "arena/backtest.py",
                      "does": "number of processes for backtest windows (1 = plain loop)"},
    # --------------------------------------------------------------- test and rehearsal switches
    "ARENA_DRY_RUN_AT": {"set_by": "scripts/release_check.py", "read_by": "scripts/tick_update.sh",
                         "does": "runs the dress rehearsal's offline tick at that ET time instead of a live one"},
    "NOW_UTC": {"set_by": "tests", "read_by": "scripts/heartbeat_mode.py", "does": "fakes the clock for the heartbeat"},
    "PROBE": {"set_by": "manual workflow runs", "read_by": "scripts/fetch_kalshi.py, scripts/fetch_events.py",
              "does": "prints response shapes instead of downloading"},
    "CHROMIUM_PATH": {"set_by": "local runs (CI uses the installed browser)", "read_by": "arena/env.py chromium_path() (scripts/ui_smoke.py) and scripts/family_card.py (same rule, no arena import)",
                      "does": "browser binary for screenshots and the website check"},
    "LIVE_SHA": {"set_by": "monitor.yml, tick.yml", "read_by": "arena/monitor.py", "does": "the live branch's commit, for the status line"},
    "CONTENT_SHA": {"set_by": "nobody today (optional)", "read_by": "arena/monitor.py", "does": "main's commit the content came from"},
    # --------------------------------------------------------------- data feeds
    "RIVALS_FETCH": {"set_by": "tick.yml, pages.yml, ci.yml", "read_by": "arena/rivals.py",
                     "does": "allows fetching rival arenas' scoreboards (never from visitors' browsers)"},
    "ALPACA_FEED": {"set_by": "nobody today (default iex)", "read_by": "arena/data.py", "does": "Alpaca stock quote feed"},
    "ALPACA_OPTIONS_FEED": {"set_by": "nobody today (default in arena/data.py)", "read_by": "arena/data.py", "does": "Alpaca option quote feed"},
    "KALSHI_SINCE": {"set_by": "manual runs (default in the script)", "read_by": "scripts/fetch_kalshi.py", "does": "first date of Kalshi history to fetch"},
    "MIN_VOLUME": {"set_by": "manual runs (default in the script)", "read_by": "scripts/fetch_kalshi.py", "does": "skip thinner Kalshi markets"},
    "MAX_PER_SERIES": {"set_by": "manual runs (default in the script)", "read_by": "scripts/fetch_kalshi.py", "does": "cap on markets per series"},
    "MAX_MINUTES": {"set_by": "kalshi.yml", "read_by": "scripts/fetch_kalshi.py", "does": "time budget for the download"},
    # --------------------------------------------------------------- secrets (values never printed)
    "ALPACA_API_KEY": {"secret": True, "set_by": "tick.yml, nightly.yml, insiders.yml, ci.yml", "read_by": "arena/data.py, scripts",
                       "does": "read-only market data key (never orders or accounts)"},
    "ALPACA_SECRET_KEY": {"secret": True, "set_by": "tick.yml, nightly.yml, insiders.yml, ci.yml", "read_by": "arena/data.py, scripts",
                          "does": "read-only market data secret"},
    "PRIVATE_WORDS": {"secret": True, "set_by": "workflows' guard steps", "read_by": "arena/privacy.py",
                      "does": "the private-words list the guard blocks"},
    "SEC_CONTACT": {"secret": True, "set_by": "insiders.yml, nightly.yml", "read_by": "scripts/fetch_insiders.py, scripts/fetch_events.py",
                    "does": "contact the SEC and bls.gov ask automated clients for"},
    "TAX_PROFILE": {"secret": True, "set_by": "nobody (owner decision, Dec 20: not passed to any workflow)",
                    "read_by": "arena/config.py", "does": "real tax setting, unused: everything public uses the generic one"},
}


PREINSTALLED_CHROMIUM = "/opt/pw-browsers/chromium"   # Claude's cloud sessions ship this build (backlog T3)


def chromium_path() -> str | None:
    """Browser for screenshots and the website check: CHROMIUM_PATH if set, else the cloud session's preinstalled
    build when present, else None (Playwright's own browser, as in GitHub Actions)."""
    import os
    from pathlib import Path
    return os.environ.get("CHROMIUM_PATH") or (PREINSTALLED_CHROMIUM if Path(PREINSTALLED_CHROMIUM).exists() else None)
