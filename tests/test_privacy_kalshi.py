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
