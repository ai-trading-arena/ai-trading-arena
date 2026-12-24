"""Roster check: validate the FAMILY_LEAGUE secret right after updating it.

    python -m arena.roster_check                 # reads FAMILY_LEAGUE (and PRIVATE_WORDS, if set)
    python -m arena.roster_check --store store   # also compares ids with the data branch's accounts
                                                 # and, after entries close, with the entries record

Run from Actions ("Roster check") after every change to the secret. Action logs are public, so every line
names a player by id (p01, p02 ...) only: never a nickname, a recipe, a symbol or the secret itself.
Exit code 1 if anything is wrong, 0 when clean.
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import date
from pathlib import Path

from . import config
from .season import ROSTER_ID, SEASON_DIR
from .strategies import MAX_OPTIONS, MAX_SHORT, MAX_SHORTS, REBALANCE_CHOICES, RESERVED, check_recipe, leg_problems, margin_use

SECRET = "FAMILY_LEAGUE"
SEASONS = ("family-league", "family-practice")   # the seasons that read the roster secret
MAX_NAME = 30


class _DuplicateKey(ValueError):
    pass


def _no_dupes(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise _DuplicateKey(k)
        out[k] = v
    return out


def season_rules() -> dict:
    """The strictest rules of the seasons the roster plays in (both allow margin, shorts and options since the
    owner's decision of Dec 24)."""
    allow_options = allow_crypto = allow_margin = allow_short = True
    max_gross = None
    for sid in SEASONS:
        f = SEASON_DIR / f"{sid}.json"
        if not f.exists():
            continue
        r = json.loads(f.read_text()).get("rules", {})
        allow_options &= r.get("allow_options", True) is not False
        allow_crypto &= r.get("allow_crypto", True) is not False
        allow_margin &= r.get("allow_margin", True) is not False
        allow_short &= r.get("allow_short") is True
        caps = [c for c in (r.get("max_gross"), 1.0 if r.get("allow_margin") is False else None) if c is not None]
        if caps:
            max_gross = min([max_gross, *caps] if max_gross is not None else caps)
    return {"allow_options": allow_options, "allow_crypto": allow_crypto, "allow_margin": allow_margin,
            "allow_short": allow_short, "max_gross": 1.0 if max_gross is None else max_gross}


def _num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def recipe_problems(p, uni: dict, rules: dict, history: Path) -> list[str]:
    """Problems with one recipe, worded without its symbols or weights (logs are public)."""
    if not isinstance(p, dict):
        return ["params must be a JSON object"]
    errs = []
    if p.get("type") != "recipe":
        errs.append('params "type" must be "recipe"')
    h = p.get("holdings")
    legs = p.get("option_legs", [])
    if not isinstance(legs, list):
        errs.append("option_legs must be a list")
        legs = []
    if not isinstance(h, dict) or (not h and not legs):
        errs.append("needs at least one holding")
    if not isinstance(h, dict):
        h = {}
    for k, why in RESERVED.items():
        if k in p:
            errs.append(why)
    bad_w = sum(1 for w in h.values() if not _num(w) or w == 0)
    if bad_w:
        errs.append(f"{bad_w} holding(s) need a number as weight (positive to buy, negative to sell short)")
    shorts = {s: -w for s, w in h.items() if _num(w) and w < 0}
    if shorts and not rules["allow_short"]:
        errs.append(f"{len(shorts)} holding(s) are shorts (negative weights), which The League does not allow")
    elif shorts:
        n = sum(1 for s in shorts if uni.get(s, {}).get("class") == "crypto")
        if n:
            errs.append(f"{n} short(s) are crypto, which can't be sold short")
        n = sum(1 for w in shorts.values() if w > MAX_SHORT + 1e-9)
        if n:
            errs.append(f"{n} short(s) are over {MAX_SHORT:.0%} of the account (the most for one short)")
        if sum(shorts.values()) > MAX_SHORTS + 1e-4:
            errs.append(f"shorts add up to more than {MAX_SHORTS:.0%}")
    if legs and not rules["allow_options"]:
        errs.append(f"{len(legs)} option bet(s), which The League does not allow")
    for i, leg in enumerate(legs, 1):
        errs += [f"option #{i}: {e.split(': ', 1)[-1]}" for e in leg_problems(leg, uni)]
    opt_w = sum(float(l["weight"]) for l in legs if isinstance(l, dict) and _num(l.get("weight")))
    if opt_w > MAX_OPTIONS + 1e-4:
        errs.append(f"option bets add up to more than {MAX_OPTIONS:.0%}")
    total = sum(abs(w) for w in h.values() if _num(w)) + opt_w
    if total > rules["max_gross"] + 1e-4:
        errs.append(f"longs, shorts and options add up to more than {rules['max_gross']:.0%} of the account")
    if not rules["allow_margin"] and sum(w for w in h.values() if _num(w) and w > 0) + opt_w > 1.0001:
        errs.append("weights add up to more than 100% (no borrowing in The League)")
    elif not errs:
        try:
            used = margin_use(p)
        except (TypeError, ValueError, KeyError, AttributeError):
            used = 0.0
        if used > 1.0001:
            errs.append(f"needs {used:.0%} of the account as margin; the broker allows 100% (Reg T)")
    opts = [s for s in h if " " in s]
    if opts:
        errs.append(f"{len(opts)} holding(s) are option symbols: options go in option_legs")
    under = [l.get("under") for l in legs if isinstance(l, dict) and isinstance(l.get("under"), str)]
    unknown = [s for s in h if " " not in s and s not in uni]
    if unknown:
        errs.append(f"{len(unknown)} holding(s) not in config/universe.json")
    if not rules["allow_crypto"]:
        n = sum(1 for s in h if uni.get(s, {}).get("class") == "crypto")
        if n:
            errs.append(f"{n} holding(s) are crypto, which The League does not allow")
    no_hist = [s for s in sorted(set(h) | set(under)) if s in uni and not (history / f"{s.replace('^', '_')}.csv").exists()]
    if no_hist:
        errs.append(f"{len(no_hist)} holding(s) have no price history in data/history yet (the nightly job fetches it)")
    if p.get("rebalance", "never") not in REBALANCE_CHOICES:
        errs.append(f"rebalance must be one of {', '.join(REBALANCE_CHOICES)}")
    stop = p.get("trailing_stop", 1.0)
    if not _num(stop) or not 0.02 <= stop <= 1.0:
        errs.append("trailing_stop must be a number from 0.02 to 1.0 (1.0 = no stop)")
    if p.get("stop_basis", "trailing") not in ("trailing", "purchase"):
        errs.append("stop_basis must be trailing or purchase")
    if "rebalance_band" in p and (not _num(p["rebalance_band"]) or not 0 < p["rebalance_band"] <= 1):
        errs.append("rebalance_band must be a number above 0 and at most 1")
    park = p.get("park_in")
    if park is not None and park not in uni:
        errs.append("park_in is not in config/universe.json")
    if "stay_out_after_stop" in p and not isinstance(p["stay_out_after_stop"], bool):
        errs.append("stay_out_after_stop must be true or false")
    if not errs:
        # Belt and braces: the engine's own recipe check must agree. Its messages name symbols, so count only.
        try:
            n = len(check_recipe(p, uni, rules))
        except (TypeError, ValueError, AttributeError) as e:
            errs.append(f"the engine's recipe check failed ({type(e).__name__})")
        else:
            if n:
                errs.append(f"fails the engine's recipe check ({n} problem(s))")
    return errs


def existing_ids(store: Path) -> dict[str, list[str]]:
    """{player id: [seasons where it already has an account]} from the data branch's state files."""
    out: dict[str, list[str]] = {}
    for sid in SEASONS:
        d = store / "seasons" / sid / "state"
        for f in sorted(d.glob("p*.json")) if d.is_dir() else []:
            if ROSTER_ID.match(f.stem):
                out.setdefault(f.stem, []).append(sid)
    return out


def entries_lines(comps: dict, store: Path | None, day: str | None = None) -> tuple[list[str], list[str]]:
    """(problems, notes) for entries close (P-20261223-6), by id: compares the roster with the record the first
    trading tick after the deadline wrote in the data branch. Read-only."""
    from . import entries
    probs: list[str] = []
    notes: list[str] = []
    f = SEASON_DIR / "family-league.json"
    if not f.exists():
        return probs, notes
    s = json.loads(f.read_text())
    close = entries.closes(s)
    if not close:
        return probs, notes
    day = day or entries.today()
    name = s.get("name", s["id"])
    if day <= close:
        notes.append(f"{name}: entries close {close}; after that a new player or a recipe changed outside the "
                     "monthly change window is refused")
        return probs, notes
    if store is None:
        notes.append(f"{name}: entries closed {close}, but without --store the roster can't be compared with the record")
        return probs, notes
    lock = entries.read_lock(s["id"], store)
    good = {k: v for k, v in comps.items() if isinstance(k, str) and ROSTER_ID.match(k) and isinstance(v, dict)}
    refused, _, ns = entries.evaluate(s, good, lock, day)
    if lock is None:
        notes.append(f"{name}: entries closed {close}; no record yet, so the next trading tick records the "
                     f"{len(good)} player(s) in this roster as in")
    notes += [f"{name}: {n}" for n in ns if not n.startswith("entries closed")]
    for cid, why in sorted(refused.items()):
        probs.append(f"{cid}: {why}, so it sits out. If that is on purpose, add "
                     f"{entries.override_line(cid, good, day)} to \"entries_overrides\" in config/seasons/{s['id']}.json")
    return probs, notes


def check(raw: str | None, store: Path | None = None, private_words: str | None = None,
          history: Path | None = None, day: str | None = None) -> tuple[list[str], list[str], int]:
    """(problems, notes, players OK). Lines name players by id only."""
    probs: list[str] = []
    notes: list[str] = []
    if not raw or not raw.strip():
        return [f"{SECRET} is not set or empty"], notes, 0
    try:
        doc = json.loads(raw, object_pairs_hook=_no_dupes)
    except _DuplicateKey as e:
        k = str(e)
        what = f"player id {k}" if ROSTER_ID.match(k) else "a key"
        return [f"{SECRET} lists {what} twice (the engine would silently keep only the last one)"], notes, 0
    except ValueError as e:
        # Position only, never the text around it.
        pos = f" at line {e.lineno}, column {e.colno}" if hasattr(e, "lineno") else ""
        return [f"{SECRET} is not valid JSON{pos} (look for a trailing comma or a missing quote)"], notes, 0
    if not isinstance(doc, dict) or not isinstance(doc.get("competitors"), dict):
        return [f'{SECRET} must look like {{"competitors": {{"p01": {{...}}, ...}}}}'], notes, 0
    extra = [k for k in doc if k != "competitors"]
    if extra:
        notes.append(f"{len(extra)} top-level key(s) besides \"competitors\" are ignored")
    comps = doc["competitors"]
    if not comps:
        probs.append("the roster has no players")
    uni = config.universe()
    rules = season_rules()
    history = history or config.HISTORY_DIR
    from . import privacy
    pat = privacy.pattern(privacy.words(private_words)) if private_words else None
    today = date.today().isoformat()
    seen_names: dict[str, str] = {}
    ok = 0
    ok_ids: set = set()
    for n, (cid, c) in enumerate(comps.items(), 1):
        if not isinstance(cid, str) or not ROSTER_ID.match(cid):
            probs.append(f"player #{n}: id must look like p01, p02 (got an id of length {len(cid)})")
            continue
        mine: list[str] = []
        if not isinstance(c, dict):
            probs.append(f"{cid}: entry must be a JSON object")
            continue
        name = c.get("name")
        if not isinstance(name, str) or not name.strip():
            mine.append("needs a nickname")
        elif len(name.strip()) > MAX_NAME:
            mine.append(f"nickname is longer than {MAX_NAME} characters")
        elif name != name.strip():
            mine.append("nickname starts or ends with a space")
        else:
            key = name.casefold()
            if key in seen_names:
                mine.append(f"has the same nickname as {seen_names[key]}")
            seen_names.setdefault(key, cid)
            if ROSTER_ID.match(name.strip().lower()):
                mine.append("nickname looks like a player id")
            if pat is not None and privacy._hit(name, pat):
                mine.append("nickname contains a word from your private list, so the site would show this "
                            "player by id: change the nickname")
        if "params" not in c:
            mine.append("needs params (the recipe)")
        else:
            mine += recipe_problems(c["params"], uni, rules, history)
        if c.get("strategy", "recipe") != "recipe":
            mine.append('"strategy" must be "recipe" (or left out)')
        nxt = c.get("next")
        if nxt is not None:
            if not isinstance(nxt, dict):
                mine.append('"next" must be a JSON object with "effective" and "params"')
            else:
                eff = nxt.get("effective")
                try:
                    if not isinstance(eff, str) or len(eff) != 10:
                        raise ValueError
                    date.fromisoformat(eff)
                except ValueError:
                    mine.append('"next" needs an "effective" date written YYYY-MM-DD')
                else:
                    if eff <= today:
                        notes.append(f"{cid}: next recipe is already in effect (since {eff})")
                if "params" not in nxt:
                    mine.append('"next" needs params (the new recipe)')
                else:
                    mine += [f"next recipe: {e}" for e in recipe_problems(nxt["params"], uni, rules, history)]
        probs += [f"{cid}: {e}" for e in mine]
        ok += not mine
        if not mine:
            ok_ids.add(cid)
    if store is not None:
        have = existing_ids(store)
        if not have and not (store / "seasons").is_dir():
            notes.append("no data branch state found in the store folder: new vs existing ids not checked")
        for cid in sorted(k for k in comps if isinstance(k, str) and ROSTER_ID.match(k)):
            if cid in have:
                notes.append(f"{cid}: existing player (account in {', '.join(have[cid])}); "
                             "make sure it is still the same person")
            else:
                notes.append(f"{cid}: new player (no account yet)")
        for cid in sorted(set(have) - set(comps)):
            notes.append(f"{cid}: has an account in {', '.join(have[cid])} but is not in the roster (sits out)")
    p, n = entries_lines(comps, store, day)
    probs += p
    notes += n
    ok -= len(ok_ids & {line.split(":", 1)[0] for line in p})
    return probs, notes, ok


def main(argv: list[str]) -> int:
    store = Path(argv[argv.index("--store") + 1]) if "--store" in argv else None
    probs, notes, ok = check(os.environ.get(SECRET), store, os.environ.get("PRIVATE_WORDS") or None)
    for line in notes:
        print("NOTE:", line)
    for line in probs:
        print("PROBLEM:", line)
    if probs:
        print(f"::error::Roster check found {len(probs)} problem(s); {ok} player(s) OK. Fix the {SECRET} secret "
              "and run this check again.")
        return 1
    print(f"{ok} players OK")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
