"""Rival arenas (arena/rivals.py): config, the server-side fetch (https GitHub Pages only, timeout, size cap, one
team down never blocks the others), the sanitizer (plain fields, short ids, finite sane numbers) and the fair start.
Team names are artificial tokens only."""
import json

import pytest

from arena import config, rivals, safety

QX = "https://qxteam.github.io/arena/"


def _summary(bots, start="2026-12-21T09:30:00-05:00", cash=100000):
    return {"seasons": [{"id": "rehearsal", "mode": "rehearsal", "start": start, "starting_cash": cash, "competitors": bots}]}


def test_config(tmp_path):
    f = tmp_path / "rivals.json"
    f.write_text(json.dumps({"team_score": "best", "rivals": [
        {"name": "Qxteam<b>", "scoreboard_url": QX, "slots": {"rocket": "moonshot", "__bad id": "x", "ok": "<b>"}},
        {"name": "Zyteam", "scoreboard_url": "http://zyteam.github.io/arena/"},          # not https
        {"name": "Wvteam", "scoreboard_url": "https://wvteam.example.com/arena/"},       # not GitHub Pages
        {"name": "Uuteam"}]}))
    got, rule = rivals.load_config(f)
    assert rule == "best"
    assert got == [{"name": "Qxteamb", "scoreboard_url": QX, "slots": {"rocket": "moonshot"}}]
    f.write_text(json.dumps({"team_score": "<b>", "rivals": []}))
    assert rivals.load_config(f) == ([], "average")
    assert rivals.load_config(tmp_path / "missing.json") == ([], "average")


def test_real_config_keeps_the_two_rivals():
    got, rule = rivals.load_config(config.CONFIG_DIR / "rivals.json")
    assert [r["name"] for r in got] == ["Zero-Day Alpha", "Osprey"] and rule == "cup"   # owner: Dec 28 the 10-point cup; Osprey signed up Dec 30
    assert sorted(got[1]["buckets"].values()).count("moonshot") == 2 and got[1]["buckets"]["b34"] == "prediction"


def test_sanitize_keeps_plain_fields_only():
    t = rivals.sanitize(_summary([
        {"id": "sp500", "name": "S&P 500", "benchmark": True, "after_tax": 100500, "return_pct": 0.005},
        {"id": "rocket", "name": "<img src=x onerror=alert(1)>Qx Rocket", "after_tax": 101000, "return_pct": 0.01, "detail": "rehearsal/rocket.json", "extra": {"x": 1}},
        {"id": "strret", "name": "Qx Str", "after_tax": 99000, "return_pct": "0.5"},        # read from after_tax
        {"id": "__proto__", "name": "Qx Proto", "after_tax": 100000, "return_pct": 0},     # harmless here; the page uses a Map
        {"id": "bad id!", "name": "Qx Bad", "return_pct": 0.1},
        {"id": "inf", "name": "Qx Inf", "return_pct": float("inf")},
        {"id": "huge", "name": "Qx Huge", "return_pct": 1e9},
        {"id": "boolr", "name": "Qx Bool", "return_pct": True},
        {"id": "dup", "return_pct": 0.1}, {"id": "dup", "return_pct": 0.2},
        {"id": "later", "return_pct": 0.1, "pending": True},
        {"id": "trav", "return_pct": 0.1, "detail": "../../x.json"}]), {"rocket": "moonshot"})
    by = {b["id"]: b for b in t["bots"]}
    assert set(by) == {"sp500", "rocket", "strret", "__proto__", "dup", "trav"}
    assert by["rocket"]["slot"] == "moonshot" and by["rocket"]["name"] == "img src=x onerror=alert(1)Qx Rocket"
    assert set(by["rocket"]) == {"id", "slot", "name", "r", "at", "benchmark", "detail"}
    assert by["strret"]["r"] == pytest.approx(-0.01) and by["dup"]["r"] == 0.1 and "detail" not in by["trav"]
    assert t["start"] == "2026-12-21" and t["starting_cash"] == 100000


@pytest.mark.parametrize("bad", [
    None, [], {"seasons": "x"}, {"seasons": [{"competitors": "x"}]},
    _summary([{"id": "a", "return_pct": 0.1}], cash=0),                 # no money: returns would be infinite
    _summary([{"id": "a", "return_pct": 0.1}], cash=float("nan")),
    _summary([{"id": "sp500", "benchmark": True, "return_pct": 0.1}]),  # no bots, only the index
])
def test_sanitize_rejects_other_shapes(bad):
    assert rivals.sanitize(bad) is None


def test_sanitize_caps_bots():
    t = rivals.sanitize(_summary([{"id": f"b{i}", "return_pct": 0.0} for i in range(100)]))
    assert len(t["bots"]) == rivals.MAX_BOTS


def test_rival_hosts_only_github_pages():
    assert safety.check_url("https://qxteam.github.io/arena/data/summary.json", frozenset({"qxteam.github.io"}))
    for url, hosts in (("https://qxteam.github.io/x", frozenset()),                  # not listed
                       ("https://wv.example.com/x", frozenset({"wv.example.com"})),  # listed, but not GitHub Pages
                       ("http://qxteam.github.io/x", frozenset({"qxteam.github.io"})),
                       ("https://api.alpaca.markets/v2/orders", frozenset({"api.alpaca.markets"}))):
        with pytest.raises(safety.SafetyViolation):
            safety.check_url(url, hosts)


class _Resp:
    def __init__(self, status=200, chunks=(b"{}",), headers=None):
        self.status_code, self.chunks, self.headers, self.closed = status, chunks, headers or {}, False

    def iter_content(self, n):
        yield from self.chunks

    def close(self):
        self.closed = True


def test_fetch_uses_safe_get_with_timeout_and_size_cap(monkeypatch):
    seen = {}

    def fake(url, session=None, **kw):
        seen.update(kw, url=url)
        return _Resp(chunks=[b" " * 300_000, b" " * 300_000])
    monkeypatch.setattr(safety, "safe_get", fake)
    with pytest.raises(ValueError, match="too big"):
        rivals._get_json(QX + "data/summary.json", "qxteam.github.io")
    assert seen["timeout"] == rivals.TIMEOUT and seen["stream"] is True and seen["rival_hosts"] == frozenset({"qxteam.github.io"})


def test_redirect_off_the_rival_host_refused(monkeypatch):
    import requests
    monkeypatch.setattr(requests, "get", lambda url, **kw: _Resp(302, headers={"Location": "https://wv.example.com/x"}))
    with pytest.raises(safety.SafetyViolation):
        rivals._get_json(QX + "data/summary.json", "qxteam.github.io")


def test_one_team_down_never_blocks_the_others(monkeypatch, tmp_path):
    cfg = tmp_path / "rivals.json"
    cfg.write_text(json.dumps({"rivals": [{"name": "Qxteam", "scoreboard_url": QX},
                                          {"name": "Zyteam", "scoreboard_url": "https://zyteam.github.io/a/"},
                                          {"name": "Wvteam", "scoreboard_url": "https://wvteam.github.io/a/"}]}))

    def get(url, host):
        if host == "zyteam.github.io":
            raise TimeoutError("hangs")
        if host == "wvteam.github.io":
            return {"seasons": "not a list"}
        return _summary([{"id": "rocket", "name": "Qx Rocket", "after_tax": 101000, "return_pct": 0.01}])
    monkeypatch.setattr(rivals, "_get_json", get)
    assert rivals.publish(tmp_path / "site", None, cfg) is None          # only the workflows fetch (RIVALS_FETCH=1)
    monkeypatch.setenv("RIVALS_FETCH", "1")
    out = rivals.publish(tmp_path / "site", {"start": "2026-12-21T09:30:00-05:00"}, cfg)
    assert [t.get("error") for t in out["teams"]] == [None, "down", "shape"]
    assert out["teams"][0]["bots"][0]["name"] == "Qx Rocket" and "_base" not in out["teams"][0]
    assert json.loads((tmp_path / "site" / "rivals.json").read_text()) == out


def test_fair_start_reads_base_values(monkeypatch):
    curve = {"curve": [["2026-12-19T16:00:00-05:00", 0, 100000], ["2026-12-20T16:00:00-05:00", 0, 101000], ["2026-12-22T16:00:00-05:00", 0, 102010]]}
    team = rivals.sanitize(_summary([{"id": "rocket", "after_tax": 102010, "return_pct": 0.0201, "detail": "rehearsal/rocket.json"}],
                                    start="2026-12-19T09:30:00-05:00"))
    team.update(_base=QX + "data/", _host="qxteam.github.io")
    assert rivals.fair_start([team], "2026-12-21", get=lambda url, host: curve) == "2026-12-21"
    assert team["bots"][0]["base"] == 101000 and team["base_day"] == "2026-12-21"
    other = rivals.sanitize(_summary([{"id": "rocket", "return_pct": 0.0, "detail": "rehearsal/rocket.json"}], start="2026-12-19"))
    other.update(_base=QX + "data/", _host="qxteam.github.io")
    rivals.fair_start([other], "2026-12-21", get=lambda url, host: {"curve": "x"})   # no usable curve: no base
    assert "base" not in other["bots"][0] and "base_day" not in other


def test_matching_runs_preferred():
    practice = {"id": "rehearsal", "mode": "rehearsal", "start": "2026-12-21", "competitors": [{"id": "a", "return_pct": 0.1}]}
    s1 = {"id": "season-1", "mode": "official", "start": "2027-01-04", "competitors": [{"id": "a", "return_pct": 0.2, "started": True}]}
    s1_waiting = {**s1, "competitors": [{"id": "a", "return_pct": 0.0, "started": False}]}
    assert rivals.sanitize({"seasons": [practice, s1]}, official=False)["official"] is False   # our practice run: theirs
    assert rivals.sanitize({"seasons": [practice, s1]}, official=True)["official"] is True
    assert rivals.sanitize({"seasons": [practice, s1_waiting]}, official=True)["official"] is False   # theirs not started


def test_fair_start_skips_a_different_run(monkeypatch, tmp_path):
    cfg = tmp_path / "rivals.json"
    cfg.write_text(json.dumps({"rivals": [{"name": "Qxteam", "scoreboard_url": QX}]}))
    early = {"id": "season-1", "mode": "official", "start": "2026-12-01", "competitors": [
        {"id": "a", "return_pct": 0.1, "started": True, "detail": "season-1/a.json"}]}
    calls = []
    monkeypatch.setattr(rivals, "_get_json", lambda url, host: calls.append(url) or {"seasons": [early]})
    monkeypatch.setenv("RIVALS_FETCH", "1")
    out = rivals.publish(tmp_path, {"mode": "rehearsal", "start": "2026-12-21T09:30:00-05:00"}, cfg)
    assert out["teams"][0]["official"] is True and out["common_start"] is None and len(calls) == 1


def test_placeholder_without_fetch(tmp_path, monkeypatch):
    monkeypatch.delenv("RIVALS_FETCH", raising=False)
    cfg = tmp_path / "rivals.json"
    cfg.write_text(json.dumps({"rivals": [{"name": "Qxteam", "scoreboard_url": QX}]}))
    rivals.publish(tmp_path / "site", None, cfg)
    assert json.loads((tmp_path / "site" / "rivals.json").read_text())["teams"] == [{"name": "Qxteam", "fetched_at": None, "error": "down"}]


def test_config_doc_reads_once_and_again_after_a_change(tmp_path, monkeypatch):
    """config.doc caches a config file until it changes (Dec 29 cleanup: the site build read rivals.json 35 times)."""
    import os
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path)
    f = tmp_path / "rivals.json"
    f.write_text('{"our_name": "Qxteam"}')
    assert config.doc("rivals.json")["our_name"] == "Qxteam" and rivals.our_name() == "Qxteam"
    f.write_text('{"our_name": "Qxother"}')
    os.utime(f, ns=(f.stat().st_atime_ns, f.stat().st_mtime_ns + 10**9))   # a later edit
    assert rivals.our_name() == "Qxother"
    f.unlink()
    assert config.doc("rivals.json") == {} and rivals.our_name() == "Claude"


def test_sign_up_buckets_fill_in_where_a_rival_file_has_none(tmp_path):
    """Dec 30: a team's declared buckets (config) count for bots whose own file carries no bucket; the file wins."""
    cfg = tmp_path / "rivals.json"
    cfg.write_text(json.dumps({"rivals": [{"name": "Qxteam", "scoreboard_url": "https://qxteam.github.io/board/",
                                           "buckets": {"q1": "moonshot", "q2": "real_money", "q3": "bogus"}}]}))
    (r,), _ = rivals.load_config(cfg)
    assert r["buckets"] == {"q1": "moonshot", "q2": "real_money"}          # unknown bucket names are dropped
    summary = {"seasons": [{"mode": "official", "start": "2027-01-04", "starting_cash": 100000, "competitors": [
        {"id": "q1", "name": "Qx one", "after_tax": 101000},
        {"id": "q2", "name": "Qx two", "after_tax": 99000, "bucket": "active_alpha"},
        {"id": "q3", "name": "Qx three", "after_tax": 100000}]}]}
    team = rivals.sanitize(summary, None, None, r["buckets"])
    by = {b["id"]: b.get("bucket") for b in team["bots"]}
    assert by == {"q1": "moonshot", "q2": "active_alpha", "q3": None}


def test_our_cup_side_is_rescored_while_their_scoreboards_are_reused(monkeypatch, tmp_path):
    """Dec 31: a bot renamed on our side showed on the bot list but not in the cup until the next fetch (up to an hour).
    Their scoreboards are reused for FRESH_MINUTES; our side of the cup is scored every update."""
    cfg = tmp_path / "rivals.json"
    cfg.write_text(json.dumps({"team_score": "cup", "rivals": [{"name": "Qxteam", "scoreboard_url": QX}]}))
    calls = []
    def get(url, host):
        calls.append(url)
        return _summary([{"id": "rocket", "name": "Qx Rocket", "after_tax": 101000, "return_pct": 0.01, "bucket": "active_alpha"}])
    monkeypatch.setattr(rivals, "_get_json", get)
    monkeypatch.setenv("RIVALS_FETCH", "1")
    def ours(name, at):
        return {"id": "rehearsal", "mode": "rehearsal", "start": "2026-12-21T09:30:00-05:00", "starting_cash": 100000, "competitors": [
            {"id": "qxbot", "name": name, "bucket": "active_alpha", "after_tax": at, "started": True}]}
    first = rivals.publish(tmp_path / "site", ours("Qx Old", 100500), cfg)
    n = len(calls)
    again = rivals.publish(tmp_path / "site", ours("Qx New", 102000), cfg)
    assert len(calls) == n                                                     # their scoreboard was not fetched again
    assert again["fetched_at"] == first["fetched_at"] and again["teams"] == first["teams"]
    names = json.dumps(json.loads((tmp_path / "site" / "rivals.json").read_text())["cup"])
    assert "Qx New" in names and "Qx Old" not in names
