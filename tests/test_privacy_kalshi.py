"""Kalshi's own text passes the private-words guard (owner, Dec 23); our text around it is still checked."""
import codecs
import json

from arena import privacy


def r13(s):
    return codecs.decode(s, "rot13")


W = r13("Dkgbja")          # a made-up private word ("Qxtown"), stored rot13 so the repo scan never sees it
NICK = r13("Dkbjare N")    # a made-up private nickname


def _store(tmp_path, reason_extra=""):
    d = tmp_path / "store"
    (d / "site").mkdir(parents=True)
    q = f"Will it snow in {W} on Christmas?"
    sym = "KXSNOW-26DEC25-QX:yes"
    (d / "site" / "crystal.json").write_text(json.dumps({
        "trades": [{"side": "buy", "sym": sym, "qty": 5, "bet": "yes", "title": q, "reason": "bold play" + reason_extra}],
        "insights": {"risky": [{"q": q, "side": "yes"}]},
    }))
    (d / "holdings.jsonl").write_text(json.dumps({"d": "2026-12-23", "w": {q: 0.1}}) + "\n")
    (d / "state.json").write_text(json.dumps({"positions": {sym: {"qty": 5, "title": q, "side": "yes"}}}))
    return d, q


def test_kalshi_question_passes_check_and_redact(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PRIVATE_WORDS", W)
    d, q = _store(tmp_path)
    assert privacy.main([str(d)]) == 0
    assert privacy.main(["--redact", str(d)]) == 0
    doc = json.loads((d / "site" / "crystal.json").read_text())
    assert doc["trades"][0]["title"] == q and doc["insights"]["risky"][0]["q"] == q   # not hidden
    assert W not in capsys.readouterr().out


def test_our_own_words_are_still_checked(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PRIVATE_WORDS", f"{W},{NICK}")
    d, q = _store(tmp_path, reason_extra=f" for {NICK}")        # our text in a bet record
    (d / "report.md").write_text(f"A note about {W}\n")          # our text outside any bet
    (d / "site" / "league.json").write_text(json.dumps({"players": [{"name": NICK, "title": W}]}))
    assert privacy.main([str(d)]) == 1
    out = capsys.readouterr().out
    assert "report.md" in out and "league.json" in out and "crystal.json" in out
    assert W not in out and NICK not in out


def test_redact_hides_our_text_but_keeps_kalshi_text(tmp_path, monkeypatch):
    monkeypatch.setenv("PRIVATE_WORDS", f"{W},{NICK}")
    d, q = _store(tmp_path, reason_extra=f" for {NICK}")
    assert privacy.main(["--redact", str(d)]) == 0
    t = json.loads((d / "site" / "crystal.json").read_text())["trades"][0]
    assert t["title"] == q and t["reason"] == privacy.HIDDEN


def test_commit_messages_get_no_kalshi_pass(monkeypatch, capsys):
    import io
    import sys
    monkeypatch.setenv("PRIVATE_WORDS", W)
    monkeypatch.setattr(sys, "stdin", io.StringIO(f"Will it snow in {W} on Christmas?\n"))
    assert privacy.main(["-"]) == 1


def test_hidden_bet_title_comes_back_from_kalshi():
    from arena import live
    from arena.predict import EventAccount

    class FakeKalshi:
        @staticmethod
        def by_ticker(ts):
            return {"KXSNOW-26DEC25-QX": {"title": "Will it snow on Christmas?", "result": "", "yes_bid": 0.4, "yes_ask": 0.5}}

    acct = EventAccount(1000)
    acct.s["positions"]["KXSNOW-26DEC25-QX:yes"] = {"qty": 5, "cost": 2.0, "title": "(hidden)", "side": "yes",
                                                     "close_time": "2026-12-26T04:59:00Z"}
    live._settle_and_mark_bets(acct, FakeKalshi, "2026-12-23T10:00:00-05:00")
    assert acct.s["positions"]["KXSNOW-26DEC25-QX:yes"]["title"] == "Will it snow on Christmas?"


def test_hidden_bet_records_are_restored_and_books_match(tmp_path, monkeypatch):
    from arena import config, live, replay, store
    from arena.predict import EventAccount
    monkeypatch.setattr(store, "root", lambda: tmp_path)
    sym, q = "KXSNOW-26DEC25-QX:yes", "Will it snow on Christmas?"
    acct = EventAccount(1000)
    acct.s["positions"][sym] = {"qty": 5, "cost": 2.0, "title": q, "side": "yes", "close_time": "2026-12-26T04:59:00Z"}
    trade = {"time": "2026-12-23T10:00:54-05:00", "side": "buy", "sym": sym, "qty": 5, "price": 0.4, "fees": 0.0,
             "reason": "bold play", "title": "(hidden)", "bet": "yes"}
    acct.s["trades"].append(dict(trade))
    acct.s["cash"] = 998.0
    store.append("s1", "crystal", "trades", [{**trade, "sym": "(hidden)"}])
    live._unhide_bet_records(acct, "s1", "crystal")
    assert acct.s["trades"][0]["title"] == q
    row = store.read_jsonl("s1", "crystal", "trades")[0]
    assert row["sym"] == sym and row["title"] == q
    assert replay._event(acct.s, store.read_jsonl("s1", "crystal", "trades")) == []


def test_kalshi_text_with_an_ampersand_still_passes(tmp_path, monkeypatch):
    # Dec 23 outage: "&..." decodes differently inside a whole line, so the allowance missed it and blocked ticks.
    monkeypatch.setenv("PRIVATE_WORDS", W)
    d = tmp_path / "store"
    d.mkdir()
    q = f"Will {W}&notes win the big game?"
    (d / "c.json").write_text(json.dumps({"trades": [{"bet": "yes", "title": q, "sym": "KXA-1:yes"}]}))
    assert privacy.main([str(d)]) == 0
    assert privacy.main(["--redact", str(d)]) == 0
    assert json.loads((d / "c.json").read_text())["trades"][0]["title"] == q


def test_redact_falls_back_to_hiding_when_the_allowance_cannot_clear_a_file(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PRIVATE_WORDS", W)
    d, q = _store(tmp_path)
    real = privacy.Masked.search
    # Simulate an allowance gap: strings on their own pass, but whole lines don't.
    monkeypatch.setattr(privacy.Masked, "search",
                        lambda self, t: self.pat.search(t) if t.lstrip()[:1] in "{[" else real(self, t))
    monkeypatch.setattr(privacy.Masked, "finditer",
                        lambda self, t: self.pat.finditer(t) if t.lstrip()[:1] in "{[" else self.pat.finditer(self._mask(t)[0]))
    assert privacy.main(["--redact", str(d)]) == 0          # never blocks the save
    t = json.loads((d / "site" / "crystal.json").read_text())["trades"][0]
    assert t["title"] == privacy.HIDDEN                       # hidden the old way instead
    assert W not in capsys.readouterr().out


def test_hidden_holdings_key_is_restored(tmp_path, monkeypatch):
    from arena import live, store
    from arena.predict import EventAccount
    monkeypatch.setattr(store, "root", lambda: tmp_path)
    acct = EventAccount(1000)
    acct.s["trades"] = [
        {"time": "2026-12-22T10:00:00-05:00", "side": "buy", "sym": "KXA:yes", "qty": 1, "price": 0.5, "title": "Old question?"},
        {"time": "2026-12-23T10:00:54-05:00", "side": "buy", "sym": "KXB:yes", "qty": 5, "price": 0.4, "title": "Will it snow on Christmas?"},
    ]
    store.append("s1", "crystal", "holdings", [{"d": "2026-12-23", "w": {"Old question?": 0.1, "(hidden)": 0.2}}])
    live._unhide_holdings(acct, "s1", "crystal")
    assert store.read_jsonl("s1", "crystal", "holdings")[0]["w"] == {"Old question?": 0.1, "Will it snow on Christmas?": 0.2}


def test_hidden_holdings_key_ambiguous_until_the_buy_times_decide(tmp_path, monkeypatch):
    """Dec 28 reset rehearsal: two bets fit a hidden key, one settled at 1:36 AM and one bought at 10:00 AM. The row
    also holds a bet bought at 10:00 AM, so it was saved after that: the early-settled bet can't be the hidden one."""
    from arena import live, store
    from arena.predict import EventAccount
    monkeypatch.setattr(store, "root", lambda: tmp_path)
    acct = EventAccount(1000)
    acct.s["trades"] = [
        {"time": "2026-12-22T11:16:07-05:00", "side": "buy", "sym": "KXD:yes", "qty": 1, "price": 0.4, "title": "Qxteam wins"},
        {"time": "2026-12-23T01:36:21-05:00", "side": "settle", "sym": "KXD:yes", "qty": 1, "price": 1.0, "title": "Qxteam wins"},
        {"time": "2026-12-23T10:00:54-05:00", "side": "buy", "sym": "KXS:yes", "qty": 5, "price": 0.37, "title": "Qxplayer wins"},
        {"time": "2026-12-23T10:00:54-05:00", "side": "buy", "sym": "KXB:yes", "qty": 5, "price": 0.5, "title": "Qxtown wins"},
    ]
    store.append("s1", "crystal", "holdings", [{"d": "2026-12-23", "w": {"Qxtown wins": 0.1, "(hidden)": 0.03}}])
    live._unhide_holdings(acct, "s1", "crystal")
    assert store.read_jsonl("s1", "crystal", "holdings")[0]["w"] == {"Qxtown wins": 0.1, "Qxplayer wins": 0.03}


def test_a_short_kalshi_subtitle_does_not_open_a_private_word_elsewhere(tmp_path, monkeypatch):
    # Security scan Dec 24: a bet whose subtitle is just the private word must not let it through in our own text.
    monkeypatch.setenv("PRIVATE_WORDS", W)
    d = tmp_path / "store"
    (d / "site").mkdir(parents=True)
    (d / "site" / "crystal.json").write_text(json.dumps({"trades": [{"bet": "yes", "title": "Snow on Christmas?",
                                                                     "subtitle": W, "sym": "KXSNOW-26DEC25-QX:yes"}]}))
    (d / "site" / "summary.json").write_text(json.dumps({"players": [{"name": f"{W} Kid"}], "note": f"Our player from {W}"}))
    assert privacy.main([str(d)]) == 1


def test_a_position_key_that_is_just_a_word_is_not_kalshi_text(tmp_path, monkeypatch):
    monkeypatch.setenv("PRIVATE_WORDS", W)
    d = tmp_path / "store"
    d.mkdir()
    (d / "state.json").write_text(json.dumps({"positions": {f"{W}:yes": {}}}))
    (d / "report.json").write_text(json.dumps({"note": f"Hello from {W}"}))
    assert privacy.main([str(d)]) == 1
