"""Rival arenas (config/rivals.json): fetch each rival's public scoreboard on our side, keep only plain fields, and
publish them as data/rivals.json, so visitors' browsers never call another site and the rivals' names pass the
private-words guard (`python -m arena.privacy --redact`) like everything else we publish.

Fetching happens only when RIVALS_FETCH=1 (the tick and Pages workflows set it); other builds (tests, the dress
rehearsal, the family card) keep the last published file. Every request goes through arena.safety.safe_get: https,
GitHub Pages hosts only, a timeout and a size cap. One unreachable team never blocks the others.

Off the tick's critical path (architecture review S1, Dec 23): scoreboards are fetched at most once an hour (a
rivals.json fetched under FRESH_MINUTES ago is kept as is), all requests together (every team's summary and the
fair-start curves) get BUDGET_S seconds and never more than the tick has left (arena.tickctx), the common-start
values found once are reused from the last file, and any error leaves the last file in place with a warning, so
rivals can never fail or stall a tick.
"""
from __future__ import annotations

import json
import math
import os
import re
import time
from datetime import datetime, timedelta
from urllib.parse import urlparse

from . import calendar as cal, config, safety, tickctx

MAX_RIVALS, MAX_BOTS, MAX_BYTES, TIMEOUT = 3, 30, 400 * 1024, 10
FRESH_MINUTES, BUDGET_S = 60, 20
RULES = ("average", "best", "total", "cup")
BUCKETS = ("moonshot", "real_money", "active_alpha", "prediction")
ID = re.compile(r"[a-z0-9_-]{1,30}", re.I)
DETAIL = re.compile(r"[\w-]{1,40}/[\w-]{1,40}\.json")
DAY = re.compile(r"\d{4}-\d\d-\d\d")


def load_config(path) -> tuple[list[dict], str]:
    """Up to 3 rivals: nickname, https GitHub Pages address, optional slot map; and the team score rule."""
    cfg = json.loads(path.read_text()) if path.exists() else {}
    out = []
    for r in cfg.get("rivals", [])[:MAX_RIVALS]:
        url = str(r.get("scoreboard_url") or "")
        u = urlparse(url)
        if u.scheme != "https" or not safety.RIVAL_HOST.fullmatch(u.netloc.lower()):
            continue
        raw = r.get("slots") if isinstance(r.get("slots"), dict) else {}
        slots = {str(k): str(v) for k, v in raw.items() if ID.fullmatch(str(k)) and ID.fullmatch(str(v))}
        # The buckets a team declared when it signed up (owner pastes them in), used for any bot whose own file has none.
        rawb = r.get("buckets") if isinstance(r.get("buckets"), dict) else {}
        buckets = {str(k): v for k, v in rawb.items() if ID.fullmatch(str(k)) and v in BUCKETS}
        out.append({"name": _text(r.get("name"), 20) or "Rival", "scoreboard_url": url.rstrip("/") + "/", **({"slots": slots} if slots else {}),
                    **({"buckets": buckets} if buckets else {})})
    rule = cfg.get("team_score", "average")
    return out, rule if rule in RULES else "average"


def _text(v, n: int) -> str:
    return re.sub(r"[\x00-\x1f<>]", "", str(v if v is not None else "")).strip()[:n]


def _num(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


def pick_season(seasons, official: bool | None = None):
    """Our panel's choice: the official season once it has started, else the practice run. With `official` set
    (True when we show Season 1, False for the practice run), a rival's matching run is preferred, so a season is
    never set against a practice run while both teams have the matching one."""
    ok = [s for s in (seasons if isinstance(seasons, list) else []) if isinstance(s, dict) and isinstance(s.get("competitors"), list)]
    off = next((s for s in ok if s.get("mode") == "official"), None)
    reh = next((s for s in ok if s.get("mode") == "rehearsal" and s.get("id") == "rehearsal"), None) \
        or next((s for s in ok if s.get("mode") == "rehearsal"), None)
    off_started = off if off and any(isinstance(c, dict) and c.get("started") for c in off["competitors"]) else None
    if official is True and off_started:
        return off_started
    if official is False and reh:
        return reh
    return off_started or reh or off or (ok[0] if ok else None)


def sanitize(summary, slots: dict | None = None, official: bool | None = None, declared: dict | None = None) -> dict | None:
    """One rival's summary.json down to the plain fields the panel uses. None if its shape isn't one we can read."""
    s = pick_season(summary.get("seasons") if isinstance(summary, dict) else None, official)
    if not s:
        return None
    cash = _num(s["starting_cash"]) if "starting_cash" in s else 100000.0
    if cash is None or not 0 < cash < 1e9:
        return None
    bots, seen = [], set()
    for c in s["competitors"]:
        if len(bots) >= MAX_BOTS:
            break
        if not isinstance(c, dict) or c.get("pending"):
            continue
        cid = str(c.get("id") or "")
        if not ID.fullmatch(cid) or cid in seen:
            continue
        at, r = _num(c.get("after_tax")), _num(c.get("return_pct"))
        if r is None and at is not None:
            r = at / cash - 1
        if r is None or not -1 <= r <= 100:
            continue
        at = at if at is not None and at >= 0 else cash * (1 + r)
        seen.add(cid)
        slot = (slots or {}).get(cid, cid)
        bot = {"id": cid, "slot": slot if ID.fullmatch(slot) else cid, "name": _text(c.get("name") or cid, 40) or cid,
               "r": round(r, 6), "at": round(at, 2), "benchmark": c.get("benchmark") is True}
        if isinstance(c.get("detail"), str) and DETAIL.fullmatch(c["detail"]):
            bot["detail"] = c["detail"]
        if c.get("bucket") in BUCKETS:   # the cup: known values only
            bot["bucket"] = c["bucket"]
        elif (declared or {}).get(cid) in BUCKETS:   # its sign-up declaration, when its file carries no bucket
            bot["bucket"] = declared[cid]
        daily = c.get("daily")
        if isinstance(daily, list):   # rules v5: [[date, pretax, after_tax], ...]; the cup's drawdown comes from it
            rows = [(r[0][:10], _num(r[1])) for r in daily[-300:]
                    if isinstance(r, list) and len(r) >= 2 and isinstance(r[0], str) and DAY.match(r[0])]
            rows = [(d, v) for d, v in rows if v is not None and v > 0]
            if rows:
                peak, worst = cash, 0.0
                for _, v in sorted(rows):
                    peak = max(peak, v)
                    worst = min(worst, v / peak - 1)
                bot.setdefault("max_dd", round(worst, 5))
        dd = _num(c.get("max_dd"))
        if dd is not None and -1 <= dd <= 0:
            bot["max_dd"] = round(dd, 5)
        bots.append(bot)
    if not any(not b["benchmark"] for b in bots):
        return None
    start = s.get("start") if isinstance(s.get("start"), str) and DAY.match(s["start"]) else None
    return {"start": start[:10] if start else None, "official": s.get("mode") == "official", "starting_cash": cash, "bots": bots}


def _get_json(url: str, host: str, timeout: float = TIMEOUT, deadline: float | None = None):
    """One rival file. `timeout` limits each wait for bytes and the whole download too: a server that drips a byte
    now and then never trips a per-read timeout (security scan L1, Dec 24), so the loop also stops at `timeout`
    seconds in all, at `deadline` (time.monotonic(), the shared rival budget) and when the tick's own budget is
    spent (arena.tickctx), with a TimeoutError that callers already count as "couldn't reach"."""
    end = time.monotonic() + timeout
    if deadline is not None:
        end = min(end, deadline)
    r = safety.safe_get(url, rival_hosts=frozenset({host}), timeout=timeout, stream=True, headers={"Accept": "application/json"})
    try:
        if r.status_code != 200:
            raise ValueError(f"status {r.status_code}")
        body = b""
        for chunk in _chunks(r):
            body += chunk
            if len(body) > MAX_BYTES:
                raise ValueError("too big")
            if time.monotonic() > end or tickctx.left() <= 0:
                raise TimeoutError("rival download ran past its time budget")
        return json.loads(body)
    finally:
        r.close()


def _chunks(r, size: int = 65536):
    """The body as it arrives. read1 returns whatever bytes are there (at most `size`), so a slow drip still comes
    back to the time checks above after every few bytes; iter_content would wait for a full `size` first."""
    raw = getattr(r, "raw", None)
    if raw is None or not hasattr(raw, "read1"):
        yield from r.iter_content(size)
        return
    while True:
        data = raw.read1(size, decode_content=True)
        if not data:
            return
        yield data


_REAL_GET = _get_json


class Budget:
    """A getter that shares one time budget across every rival request: `seconds` in all, never past the tick's own
    deadline. Once it is used up each further request fails at once (that team then reads "couldn't reach")."""

    def __init__(self, seconds: float = BUDGET_S, get=None):
        self.end = time.monotonic() + tickctx.cap(seconds)
        self.get = get or _get_json

    def left(self) -> float:
        return self.end - time.monotonic()

    def __call__(self, url: str, host: str):
        left = self.left()
        if left < 1:
            raise TimeoutError("rival time budget used up")
        if self.get is _REAL_GET:
            return self.get(url, host, timeout=min(TIMEOUT, left), deadline=self.end)
        return self.get(url, host)


def fetch_team(rival: dict, get=None, official: bool | None = None) -> dict:
    """One team, never raising: its bots, or an error flag ("down": unreachable, "shape": unreadable)."""
    get = get or _get_json
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    base, host = rival["scoreboard_url"] + "data/", urlparse(rival["scoreboard_url"]).netloc.lower()
    try:
        summary = get(base + "summary.json", host)
    except Exception:   # noqa: BLE001 - any failure (network, size, JSON, safety refusal) means "couldn't reach"
        return {"name": rival["name"], "fetched_at": now, "error": "down"}
    team = sanitize(summary, rival.get("slots"), official, rival.get("buckets"))
    if team is None:
        return {"name": rival["name"], "fetched_at": now, "error": "shape"}
    team.update(name=rival["name"], fetched_at=now, _base=base, _host=host)
    return team


def fair_start(teams: list[dict], our_start: str | None, get=None, prev: list | None = None) -> str | None:
    """If teams started on different days, give each earlier rival's bots the value they had at the close before
    the latest start (`base`), read from their curves, so the page can count returns from a common day. Returns
    that day, or None. Our own curves are on our site already (the page reads them itself). Bases never change
    once found, so a team whose bases for the same day are in `prev` (the last rivals.json's teams) reuses them."""
    get = get or _get_json
    starts = [t.get("start") for t in teams if not t.get("error")] + [our_start]
    if len(starts) < 2 or not all(starts) or len(set(starts)) == 1:
        return None
    common = max(starts)
    if common > datetime.now().astimezone().date().isoformat():
        return common   # a team hasn't started yet: no bases, the page says the dates differ
    for t in teams:
        if t.get("error") or t["start"] >= common:
            continue
        bots = [b for b in t["bots"] if not b["benchmark"]]
        old = next((p for p in prev or [] if isinstance(p, dict) and p.get("name") == t["name"] and p.get("base_day") == common), None)
        known = {b.get("id"): b.get("base") for b in (old or {}).get("bots", []) if isinstance(b, dict) and _num(b.get("base"))}
        if bots and all(b["id"] in known for b in bots):
            for b in bots:
                b["base"] = known[b["id"]]
            t["base_day"] = common
            continue
        if len(bots) > 15 or any("detail" not in b for b in bots):
            continue
        bases = {}
        try:
            for b in bots:
                curve = get(t["_base"] + b["detail"], t["_host"]).get("curve")
                pts = [p for p in (curve if isinstance(curve, list) else [])
                       if isinstance(p, list) and len(p) > 2 and isinstance(p[0], str) and DAY.match(p[0]) and (_num(p[2]) or 0) > 0]
                before = [p for p in pts if p[0][:10] < common]
                if not before:
                    raise ValueError("no value before the common start")
                bases[b["id"]] = round(before[-1][2], 2)
        except Exception:   # noqa: BLE001 - the page then says the start dates differ
            continue
        for b in bots:
            b["base"] = bases[b["id"]]
        t["base_day"] = common
    return common


def _fresh(prev: dict | None, rivals: list[dict]) -> bool:
    """The last rivals.json was fetched under FRESH_MINUTES ago, for the same teams."""
    try:
        at = datetime.fromisoformat(prev["fetched_at"])
        names = [t.get("name") for t in prev["teams"]]
    except (TypeError, KeyError, ValueError, AttributeError):
        return False
    age = datetime.now().astimezone() - at
    return timedelta(0) <= age < timedelta(minutes=FRESH_MINUTES) and names == [r["name"] for r in rivals]


def publish(site_dir, our_season: dict | None, cfg_path) -> dict | None:
    """Write site/rivals.json (only when RIVALS_FETCH=1). Returns what was written, or None when the last file is
    kept (no fetch here, fetched under an hour ago, the tick short of time, or any error). Never raises."""
    try:
        with tickctx.timed("rivals"):
            return _publish(site_dir, our_season, cfg_path)
    except Exception as e:   # noqa: BLE001 - rivals must never fail a tick (review S1)
        tickctx.warn(f"rival scoreboards were not refreshed this update ({type(e).__name__})")
        return None


def _publish(site_dir, our_season: dict | None, cfg_path) -> dict | None:
    rivals, rule = load_config(cfg_path)
    if rivals and not (site_dir / HISTORY).exists():   # an empty record until the first day, never a 404 on the page
        site_dir.mkdir(parents=True, exist_ok=True)
        (site_dir / HISTORY).write_text("[]")
    if os.environ.get("RIVALS_FETCH") != "1":
        f = site_dir / "rivals.json"
        if f.exists():
            return None
        # Not fetched here (tests, rehearsals): a placeholder, so the page shows "couldn't reach" instead of a 404.
        teams = [{"name": r["name"], "fetched_at": None, "error": "down"} for r in rivals]
        site_dir.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"fetched_at": None, "rule": rule, "common_start": None, "teams": teams}, separators=(",", ":")))
        return None
    f = site_dir / "rivals.json"
    try:
        prev = json.loads(f.read_text()) if f.exists() else None
    except (OSError, ValueError):
        prev = None
    if _fresh(prev, rivals):
        # The rivals' scoreboards are reused for up to FRESH_MINUTES, but our own side of the cup is scored again
        # every update, so our numbers and bot names are never older than the rest of the page (Dec 31: a rename
        # showed on the bot list but not in the cup until the next fetch).
        if rule == "cup" and our_season:
            out = {**prev, "rule": rule, "cup": cup_standings(our_season, prev["teams"])}
            (site_dir / "rivals.json").write_text(json.dumps(out, separators=(",", ":")))
            return out
        return None
    if tickctx.left() < 30:
        tickctx.warn("rival scoreboards were not refreshed this update: it was running low on time")
        return None
    get = Budget(BUDGET_S)
    ours_official = (our_season or {}).get("mode") == "official"
    teams = [fetch_team(r, get=get, official=ours_official) for r in rivals]
    our_start = str((our_season or {}).get("start") or "")[:10] or None
    # A fair start only compares like with like: teams showing a different kind of run are left out of it.
    common = fair_start([t for t in teams if t.get("official") == ours_official], our_start, get=get,
                        prev=(prev or {}).get("teams") if isinstance(prev, dict) else None)
    for t in teams:
        t.pop("_base", None)
        t.pop("_host", None)
        for b in t.get("bots", []):
            b.pop("detail", None)
    out = {"fetched_at": datetime.now().astimezone().isoformat(timespec="seconds"), "rule": rule,
           "common_start": common, "teams": teams}
    if rule == "cup":
        out["cup"] = cup_standings(our_season, teams)
    site_dir.mkdir(parents=True, exist_ok=True)
    (site_dir / "rivals.json").write_text(json.dumps(out, separators=(",", ":")))
    record_day(site_dir, our_season, teams, out.get("cup"))
    return out


def pending_names() -> list:
    """Rival teams signed up without a scoreboard address yet (config/rivals.json "pending_rivals")."""
    raw = config.doc("rivals.json").get("pending_rivals") or []
    return [_text(r.get("name"), 20) for r in raw[:MAX_RIVALS] if isinstance(r, dict) and _text(r.get("name"), 20)]


def cup_entry() -> dict:
    """Our Season 1 cup declaration (rules v5, due Jan 3): team name, the bot -> bucket roster and the fill model,
    published in summary.json so every team's scorer reads the same thing. Never raises."""
    roster = {str(k): v for k, v in (config.doc("rivals.json").get("buckets") or {}).items()
              if v in ("moonshot", "real_money", "active_alpha", "prediction") and ID.fullmatch(str(k))}
    return {"team": our_name(), "season": "season-1", "roster": roster,
            "fill_model": {"stocks_etfs_crypto": "shared config/arena.json slippage model (slippage_bps + impact) on live quotes",
                           "options": "live bid/ask: buy at the ask, sell at the bid, marks at the midpoint; spread over 50% of mid = no quote; last real quote carried up to 2 trading days, then intrinsic",
                           "prediction_markets": "live Kalshi bid/ask plus the pinned taker fee and $0.01 per contract slippage"}}


def our_name() -> str:
    """Our team's name in the rivalry (config/rivals.json "our_name"; owner, Dec 28)."""
    name = config.doc("rivals.json").get("our_name")
    return _text(name, 30) if isinstance(name, str) and name.strip() else "Claude"


def cup_standings(our_season: dict | None, teams: list) -> dict | None:
    """The 10-point cup (arena/cup.py) for our team and every rival that could be read. Never raises."""
    from . import cup
    try:
        ours = {"name": our_name(), "starting_cash": float((our_season or {}).get("starting_cash") or 100000.0),
                "bots": [{"id": c["id"], "name": c["name"], "bucket": c.get("bucket"), "at": c.get("after_tax"),
                          "max_dd": c.get("max_dd"), "benchmark": bool(c.get("benchmark"))}
                         for c in (our_season or {}).get("competitors", []) if c.get("started") and isinstance(c.get("after_tax"), (int, float))]}
        theirs = [{"name": t["name"], "starting_cash": t.get("starting_cash", 100000.0), "bots": t.get("bots", [])}
                  for t in teams if not t.get("error") and t.get("bots")]
        out = cup.score([ours, *theirs])
        out["season"] = (our_season or {}).get("id")
        return out
    except Exception as e:   # noqa: BLE001 - a scoring hiccup must never fail a tick
        tickctx.warn(f"rival cup not scored this update ({type(e).__name__})")
        return None


HISTORY = "rivals_history.json"   # one row per New York day: each team's average and best bot return (R1, Dec 28)


def _team_scores(rows: list) -> dict | None:
    rs = [b["r"] for b in rows if isinstance(b, dict) and not b.get("benchmark") and isinstance(b.get("r"), (int, float))]
    return {"avg": round(sum(rs) / len(rs), 5), "best": round(max(rs), 5), "n": len(rs)} if rs else None


def record_day(site_dir, our_season: dict | None, teams: list, cup_out: dict | None = None) -> None:
    """Keep the day's scores for the rivalry's daily story (backlog R1): ours from our season's bots, theirs from each
    reachable scoreboard, and each team's cup points when the cup was scored (Dec 29: the Leaderboard's "since the
    last close" line). The last update of a day wins; the file keeps the latest 200 days. Never raises."""
    try:
        ours = _team_scores([{"r": c.get("return_pct"), "benchmark": c.get("benchmark")}
                             for c in (our_season or {}).get("competitors", []) if c.get("started") and not c.get("pending")])
        theirs = {t["name"]: sc for t in teams if not t.get("error") and (sc := _team_scores(t.get("bots") or []))}
        if not ours or not theirs:
            return
        f = site_dir / HISTORY
        try:
            rows = json.loads(f.read_text()) if f.exists() else []
        except (OSError, ValueError):
            rows = []
        rows = [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []
        day = datetime.now(cal.ET).date().isoformat()
        season = (our_season or {}).get("id")
        rows = [r for r in rows if r.get("d") != day or r.get("season") != season]
        row = {"d": day, "season": season, "us": ours, "them": theirs}
        if isinstance(cup_out, dict) and isinstance(cup_out.get("points"), dict):
            row["cup"] = cup_out["points"]
        rows.append(row)
        f.write_text(json.dumps(sorted(rows, key=lambda r: (r["d"], str(r.get("season"))))[-200:], separators=(",", ":")))
    except Exception as e:   # noqa: BLE001 - the history is a nice-to-have: never fail a tick over it
        tickctx.warn(f"rival history not updated ({type(e).__name__})")
