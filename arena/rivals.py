"""Rival arenas (config/rivals.json): fetch each rival's public scoreboard on our side, keep only plain fields, and
publish them as data/rivals.json, so visitors' browsers never call another site and the rivals' names pass the
private-words guard (`python -m arena.privacy --redact`) like everything else we publish.

Fetching happens only when RIVALS_FETCH=1 (the tick and Pages workflows set it); other builds (tests, the dress
rehearsal, the family card) keep the last published file. Every request goes through arena.safety.safe_get: https,
GitHub Pages hosts only, a timeout and a size cap. One unreachable team never blocks the others.
"""
from __future__ import annotations

import json
import math
import os
import re
from datetime import datetime
from urllib.parse import urlparse

from . import safety

MAX_RIVALS, MAX_BOTS, MAX_BYTES, TIMEOUT = 3, 30, 400 * 1024, 10
RULES = ("average", "best", "total")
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
        out.append({"name": _text(r.get("name"), 20) or "Rival", "scoreboard_url": url.rstrip("/") + "/", **({"slots": slots} if slots else {})})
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


def sanitize(summary, slots: dict | None = None, official: bool | None = None) -> dict | None:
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
        bots.append(bot)
    if not any(not b["benchmark"] for b in bots):
        return None
    start = s.get("start") if isinstance(s.get("start"), str) and DAY.match(s["start"]) else None
    return {"start": start[:10] if start else None, "official": s.get("mode") == "official", "starting_cash": cash, "bots": bots}


def _get_json(url: str, host: str):
    r = safety.safe_get(url, rival_hosts=frozenset({host}), timeout=TIMEOUT, stream=True, headers={"Accept": "application/json"})
    try:
        if r.status_code != 200:
            raise ValueError(f"status {r.status_code}")
        body = b""
        for chunk in r.iter_content(65536):
            body += chunk
            if len(body) > MAX_BYTES:
                raise ValueError("too big")
        return json.loads(body)
    finally:
        r.close()


def fetch_team(rival: dict, get=None, official: bool | None = None) -> dict:
    """One team, never raising: its bots, or an error flag ("down": unreachable, "shape": unreadable)."""
    get = get or _get_json
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    base, host = rival["scoreboard_url"] + "data/", urlparse(rival["scoreboard_url"]).netloc.lower()
    try:
        summary = get(base + "summary.json", host)
    except Exception:   # noqa: BLE001 - any failure (network, size, JSON, safety refusal) means "couldn't reach"
        return {"name": rival["name"], "fetched_at": now, "error": "down"}
    team = sanitize(summary, rival.get("slots"), official)
    if team is None:
        return {"name": rival["name"], "fetched_at": now, "error": "shape"}
    team.update(name=rival["name"], fetched_at=now, _base=base, _host=host)
    return team


def fair_start(teams: list[dict], our_start: str | None, get=None) -> str | None:
    """If teams started on different days, give each earlier rival's bots the value they had at the close before
    the latest start (`base`), read from their curves, so the page can count returns from a common day. Returns
    that day, or None. Our own curves are on our site already (the page reads them itself)."""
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


def publish(site_dir, our_season: dict | None, cfg_path) -> dict | None:
    """Write site/rivals.json (only when RIVALS_FETCH=1). Returns what was written."""
    rivals, rule = load_config(cfg_path)
    if os.environ.get("RIVALS_FETCH") != "1":
        f = site_dir / "rivals.json"
        if f.exists():
            return None
        # Not fetched here (tests, rehearsals): a placeholder, so the page shows "couldn't reach" instead of a 404.
        teams = [{"name": r["name"], "fetched_at": None, "error": "down"} for r in rivals]
        site_dir.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"fetched_at": None, "rule": rule, "common_start": None, "teams": teams}, separators=(",", ":")))
        return None
    ours_official = (our_season or {}).get("mode") == "official"
    teams = [fetch_team(r, official=ours_official) for r in rivals]
    our_start = str((our_season or {}).get("start") or "")[:10] or None
    # A fair start only compares like with like: teams showing a different kind of run are left out of it.
    common = fair_start([t for t in teams if t.get("official") == ours_official], our_start)
    for t in teams:
        t.pop("_base", None)
        t.pop("_host", None)
        for b in t.get("bots", []):
            b.pop("detail", None)
    out = {"fetched_at": datetime.now().astimezone().isoformat(timespec="seconds"), "rule": rule,
           "common_start": common, "teams": teams}
    site_dir.mkdir(parents=True, exist_ok=True)
    (site_dir / "rivals.json").write_text(json.dumps(out, separators=(",", ":")))
    return out
