"""Guard: what visitors read about each bot keeps up with what the bot really does.

Strategy changes ship often (Claude may rework any bot inside its charter), and the words about a bot live in other
files: config/personalities.json ("bio" and "strategy", shown on the bot's profile, the About tab and the family
card), config/charters.json ("core"), reports/bot_notes.json ("thoughts", "testing_next") and the docs. In December
these fell behind more than once (Crystal Ball's page still described kid-friendly topics only after the owner opened
every topic; Moonshot's still said "half its money" in options after bold-play sizing). These tests catch the most
likely kinds of drift without pinning exact wording:

1. every Season 1 bot has a bio, a strategy line, a charter and notes;
2. a number the text states about a setting (Crystal Ball's open bets, price band, hours; Moonshot's option strike,
   length and bet size; Whale Watcher's insider rule; ...) matches the setting it describes;
3. dollar figures are only goals, the starting cash or settings, never backtest results that go stale nightly;
4. facts that follow from the settings are not contradicted (Crystal Ball's topics and all-day scanning, Moonshot's
   bold-play sizing and real option prices, Whale Watcher's S&P 500 filler, Aggressive's missing stop);
5. a bot's notes are at least as new as the newest CHANGELOG line and changes.json entry about that bot.

If one fails after a strategy change, update the words (see the checklist in .claude/skills/arena-builder), not
the test.
"""
from __future__ import annotations

import json
import re

import pytest

from arena import config, predict
from arena.site import bold_slice

ROOT = config.CONFIG_DIR.parent
PERS = json.loads((config.CONFIG_DIR / "personalities.json").read_text())
CHARTERS = json.loads((config.CONFIG_DIR / "charters.json").read_text())
NOTES = json.loads((ROOT / "reports" / "bot_notes.json").read_text())
CHANGES = json.loads((ROOT / "reports" / "changes.json").read_text())
STRAT = config.strategies()
PM = predict.rules()
SEASON = json.loads((config.CONFIG_DIR / "seasons" / "season-1.json").read_text())
BOTS = {cid: c for cid, c in SEASON["competitors"].items()}
START = SEASON["starting_cash"]


def texts(cid: str) -> dict[str, str]:
    """Every sentence about one bot that visitors read, by where it comes from."""
    p, ch, n = PERS.get(cid, {}), CHARTERS.get(cid, {}), NOTES.get(cid, {})
    return {"personalities.bio": p.get("bio", ""), "personalities.strategy": p.get("strategy", ""),
            "charters.core": ch.get("core", ""), "charters.may_use": " ".join(ch.get("may_use", [])),
            "bot_notes.thoughts": n.get("thoughts", ""), "bot_notes.testing_next": n.get("testing_next", "")}


def params(cid: str) -> dict:
    return STRAT.get(BOTS[cid]["strategy"], {})


def test_every_bot_has_its_words():
    for cid in BOTS:
        p = PERS.get(cid, {})
        for k in ("avatar", "tagline", "bio", "strategy"):
            assert p.get(k), f"config/personalities.json: {cid} needs a '{k}'"
        assert CHARTERS.get(cid, {}).get("core"), f"config/charters.json: {cid} needs a charter"
        n = NOTES.get(cid, {})
        for k in ("updated", "thoughts", "testing_next"):
            assert n.get(k), f"reports/bot_notes.json: {cid} needs '{k}'"


def test_plain_text_rules():
    for cid in BOTS:
        for where, t in texts(cid).items():
            assert "\u2014" not in t and "\u2013" not in t, f"{where} ({cid}): no em or en dashes"


# ------------------------------------------------------------------ 2. numbers in the text match the settings
def _pct(x: float) -> int:
    return round(x * 100)


def _hour(h: int) -> tuple[int, str]:
    return (h % 12 or 12, "AM" if h < 12 else "PM")


def number_rules() -> list[tuple[str, str, object]]:
    """(bot, regex, expected): wherever the regex matches that bot's text, the captured numbers must be `expected`."""
    st, m, o = PM["strategy"], params("moonshot"), params("moonshot").get("options", {})
    rules = [
        ("crystal", r"up to (\d+) (?:open )?bets", st["max_positions"]),
        ("crystal", r"keeps (\d+) open bets", st["max_positions"]),
        ("crystal", r"between (\d+)% and (\d+)%", (_pct(st["price_low"]), _pct(st["price_high"]))),
        ("crystal", r"\((\d+) to (\d+) cents\)|(?<!\$)\b(\d+) to (\d+) cents", (_pct(st["price_low"]), _pct(st["price_high"]))),
        ("crystal", r"(?:close|end)s? within (\d+) days", st["max_days_to_close"]),
        ("crystal", r"(\d+) (AM|PM) to (\d+) (AM|PM)",
         (*_hour(st["decide_after_hour_et"]), *_hour(st.get("scan_until_hour_et", st["decide_after_hour_et"])))),
        ("crystal", r"more than (\d+)% of a market", _pct(st["max_share_of_volume"])),
        ("crystal", r"(\d+)% of (?:its|the) account on one game", _pct(st.get("max_share_per_event", 0))),
        ("moonshot", r"(\d+)% above (?:today's|the current) price", _pct(o.get("otm", 0))),
        ("moonshot", r"(\d+) days out", o.get("dte")),
        ("moonshot", r"(\d+)% of its money in options at the start", _pct(bold_slice(o, BOTS["moonshot"]["goal"], START))),
        ("moonshot", r"shrinking to (\d+)%", _pct((o.get("bold") or {}).get("min", o.get("premium_frac", 0)))),
        ("moonshot", r"(\d+) days before (?:they|it) expires?", o.get("roll_dte")),
        ("aggressive", r"up to (\d+) at a time", params("aggressive").get("slots")),
        ("aggressive", r"(\d+)-day trend", params("aggressive").get("trend_sma")),
        ("aggressive", r"after (\d+) (?:trading )?days", params("aggressive").get("max_hold")),
        ("steady", r"top (\d+)\b", params("steady").get("top_n")),
        ("steady", r"up to (\d+(?:\.\d+)?)x", f"{params('steady').get('max_gross'):g}"),
        ("steady", r"(\d+)% safety net", _pct(params("steady").get("trailing_stop", 1))),
        ("cautious", r"(\d+)-day trend", params("cautious").get("trend_sma")),
        ("cautious", r"(\d+)% in one fund", _pct(params("cautious").get("max_weight", 1))),
        ("whale", r"(\d+) or more (?:company )?(?:insiders|bosses)", params("whale").get("min_insiders")),
        ("whale", r"\$(\d+)M\+", round(params("whale").get("min_usd", 0) / 1e6)),
        ("whale", r"last (\d+) days", params("whale").get("lookback_days")),
        ("whale", r"up to (\d+) of them", params("whale").get("top_n")),
        ("whale", r"(\d+)% safety net", _pct(params("whale").get("trailing_stop", 1))),
        ("claude", r"at most (\d+)% in one", _pct(params("claude").get("max_weight", 1))),
    ]
    return rules


def _norm(v):
    if isinstance(v, tuple):
        return tuple(str(x) for x in v)
    return (str(v),)


@pytest.mark.parametrize("bot,pattern,expected", number_rules())
def test_numbers_in_text_match_settings(bot, pattern, expected):
    for where, t in texts(bot).items():
        for mt in re.finditer(pattern, t):
            got = tuple(g for g in mt.groups() if g is not None)
            assert got == _norm(expected), (f"{where} ({bot}) says '{mt.group(0)}' but the setting is {expected}: "
                                            "update the words to match the strategy")


def test_architecture_table_matches_crystal_ball():
    row = next((ln for ln in (ROOT / "docs" / "ARCHITECTURE.md").read_text().splitlines() if ln.startswith("| Crystal Ball")), "")
    for mt in re.finditer(r"up to (\d+) open", row):
        assert int(mt.group(1)) == PM["strategy"]["max_positions"], "docs/ARCHITECTURE.md: Crystal Ball's open bets"


# ------------------------------------------------------------------ 3. no stale backtest dollar figures
MONEY = re.compile(r"\$(\d[\d,]*(?:\.\d+)?)\s*(million|M|K)?\b")


def _amount(num: str, unit: str | None) -> float:
    x = float(num.replace(",", ""))
    return x * {"million": 1e6, "M": 1e6, "K": 1e3}.get(unit or "", 1)


def test_dollar_figures_are_goals_or_settings():
    for cid in BOTS:
        p = params(cid)
        allowed = {START, BOTS[cid].get("goal") or 0} | {float(v) for v in p.values()
                                                       if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 1000}
        for where, t in texts(cid).items():
            for mt in MONEY.finditer(t):
                v = _amount(mt.group(1), mt.group(2))
                assert v in allowed, (f"{where} ({cid}) says '{mt.group(0)}': dollar figures in bot text should be its goal, "
                                      "the starting cash or a setting. Backtest results change nightly; the site shows them from data.")


# ------------------------------------------------------------------ 4. facts that follow from the settings
def _all(cid: str) -> str:
    return " ".join(texts(cid).values())


def test_crystal_ball_topics_and_hours():
    t = _all("crystal")
    if PM["allowed_categories"] == "all":
        for where in ("personalities.strategy", "charters.core"):
            assert re.search(r"(every|any) topic", texts("crystal")[where]), f"{where} (crystal): every topic is open now"
        assert not re.search(r"kid-friendly (yes-or-no )?(questions|topics|categories) \(|allowed categories", t), \
            "Crystal Ball's text still lists a limited set of topics; every topic is open except violence, crime and death"
        assert "violence, crime" in texts("crystal")["personalities.strategy"], "say which topics it skips"
    st = PM["strategy"]
    if st.get("scan_until_hour_et", st["decide_after_hour_et"]) > st["decide_after_hour_et"]:
        assert "once a day" not in t, "Crystal Ball looks for bets all day, not once a day"


def test_moonshot_options_words():
    o = params("moonshot").get("options", {})
    t = _all("moonshot") + " " + (ROOT / "dashboard" / "index.html").read_text()
    t += " " + (ROOT / "dashboard" / "js" / "learn.js").read_text()
    if o.get("bold"):
        assert not re.search(r"\b(?:puts )?half (?:of )?its money (?:into|in) (?:call )?options", t), \
            "Moonshot's option slice is sized by bold play now, not a fixed half"
    # Live ticks trade real listed contracts (arena/live.py option_context); only the backtest uses the model.
    assert not re.search(r"model[- ]priced|options? (?:are|is) priced (?:with|by) (?:a |the )?(?:pricing )?model", _all("moonshot")), \
        "Moonshot trades real listed options at market prices; only its backtest uses a pricing model"
    assert not re.search(r"options engine is being built|will need (?:them|options)", t), "Moonshot already uses options"


def test_whale_and_aggressive_words():
    if params("whale").get("fallback"):
        assert "S&P 500" in PERS["whale"]["strategy"], "Whale Watcher parks spare money in the S&P 500: say so"
    if params("aggressive").get("trailing_stop", 1) >= 1:
        assert not re.search(r"\d+% safety net", _all("aggressive")), "Aggressive has no trailing stop"


# ------------------------------------------------------------------ 5. notes at least as new as the latest change
def _changelog_dates() -> dict[str, str]:
    """Newest CHANGELOG date per bot, counting only entries that name the bot near the start (the entry is about
    it), not passing mentions further on. Claude's Pick (a new pick every night) and the benchmark are left out."""
    names = {cid: BOTS[cid]["name"] for cid in BOTS if cid not in ("claude", "sp500")}
    out: dict[str, str] = {}
    for line in (ROOT / "reports" / "CHANGELOG.md").read_text().splitlines():
        mt = re.match(r"- (\d{4}-\d{2}-\d{2}): (.*)", line)
        if not mt:
            continue
        for cid, nm in names.items():
            if nm in mt.group(2)[:60]:
                out[cid] = max(out.get(cid, ""), mt.group(1))
    return out


def test_notes_newer_than_changelog_and_changes():
    latest = _changelog_dates()
    for c in CHANGES:
        if c["bot"] in BOTS and c["bot"] not in ("claude", "sp500"):
            latest[c["bot"]] = max(latest.get(c["bot"], ""), c["date"])
    for cid, d in latest.items():
        assert NOTES[cid]["updated"] >= d, (f"reports/bot_notes.json: {cid} notes are from {NOTES[cid]['updated']} but its "
                                            f"latest change is from {d}. Refresh its thoughts and testing_next (and "
                                            "config/personalities.json if the strategy changed).")
