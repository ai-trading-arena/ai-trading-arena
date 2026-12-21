"""Redirects can't sneak past the host allowlist, keys don't follow a redirect to another host, and a stale
Alpaca last trade is not used as a live price. requests is mocked: no network."""
import pandas as pd
import pytest

from arena import safety
from arena.safety import SafetyViolation, safe_get


class Resp:
    def __init__(self, status=200, location=None, body=None):
        self.status_code = status
        self.headers = {"Location": location} if location else {}
        self._body = body or {}

    def json(self):
        return self._body

    def raise_for_status(self):
        pass

    def close(self):
        pass


class FakeGet:
    """Stands in for requests.get: answers each call from a list and records what was sent."""

    def __init__(self, *responses):
        self.responses, self.calls = list(responses), []

    def __call__(self, url, headers=None, allow_redirects=True, **kw):
        assert allow_redirects is False
        self.calls.append({"url": url, "headers": dict(headers or {}), **kw})
        return self.responses.pop(0)


@pytest.fixture
def fake(monkeypatch):
    import requests

    def install(*responses):
        g = FakeGet(*responses)
        monkeypatch.setattr(requests, "get", g)
        return g
    return install


KEYS = {"APCA-API-KEY-ID": "id", "APCA-API-SECRET-KEY": "secret", "User-Agent": "research someone@example.com"}


def test_redirect_to_allowed_host_is_followed(fake):
    g = fake(Resp(302, "/v2/stocks/snapshots?x=1"), Resp(200, body={"ok": 1}))
    r = safe_get("https://data.alpaca.markets/v2/old", headers=KEYS, params={"a": 1}, timeout=5)
    assert r.json() == {"ok": 1}
    assert g.calls[1]["url"] == "https://data.alpaca.markets/v2/stocks/snapshots?x=1"
    assert g.calls[1]["headers"]["APCA-API-KEY-ID"] == "id"        # same host: keys kept
    assert "params" not in g.calls[1] and g.calls[1]["timeout"] == 5


def test_redirect_to_disallowed_host_raises(fake):
    g = fake(Resp(301, "https://evil.example.com/steal"))
    with pytest.raises(SafetyViolation):
        safe_get("https://www.sec.gov/files/x.zip", headers=KEYS)
    assert len(g.calls) == 1


def test_redirect_to_trading_host_raises(fake):
    fake(Resp(307, "https://paper-api.alpaca.markets/v2/orders"))
    with pytest.raises(SafetyViolation, match="trading endpoint"):
        safe_get("https://data.alpaca.markets/v2/stocks/snapshots", headers=KEYS)


def test_redirect_to_forbidden_path_raises(fake):
    fake(Resp(302, "/trade-api/v2/portfolio/orders"))
    with pytest.raises(SafetyViolation):
        safe_get("https://api.elections.kalshi.com/trade-api/v2/markets")


def test_keys_and_contact_dropped_when_host_changes(fake):
    g = fake(Resp(302, "https://query2.finance.yahoo.com/v8/x"), Resp(200))
    safe_get("https://query1.finance.yahoo.com/v8/x", headers=KEYS)
    sent = {k: v for k, v in g.calls[1]["headers"].items() if v is not None}
    assert "APCA-API-KEY-ID" not in sent and "APCA-API-SECRET-KEY" not in sent
    assert "@" not in sent["User-Agent"]


def test_session_headers_dropped_when_host_changes():
    import requests
    s = requests.Session()
    s.headers["User-Agent"] = "research someone@example.com"
    s.headers["APCA-API-KEY-ID"] = "id"
    seen = []

    def send(req, **kw):
        seen.append(req)
        return Resp(302, "https://query2.finance.yahoo.com/b") if len(seen) == 1 else Resp(200)
    s.send = send
    safe_get("https://query1.finance.yahoo.com/a", session=s)
    assert seen[0].headers["User-Agent"].endswith("someone@example.com")
    assert "APCA-API-KEY-ID" not in seen[1].headers and "@" not in seen[1].headers.get("User-Agent", "")


def test_more_than_three_hops_raises(fake):
    hops = [Resp(302, f"/hop{k}") for k in range(safety.MAX_REDIRECTS + 1)]
    g = fake(*hops)
    with pytest.raises(SafetyViolation, match="too many redirects"):
        safe_get("https://www.sec.gov/start")
    assert len(g.calls) == safety.MAX_REDIRECTS + 1


def test_three_hops_is_fine(fake):
    fake(*[Resp(302, f"/hop{k}") for k in range(safety.MAX_REDIRECTS)], Resp(200, body={"ok": 1}))
    assert safe_get("https://www.sec.gov/start").json() == {"ok": 1}


def test_first_url_still_checked(fake):
    g = fake()
    with pytest.raises(SafetyViolation):
        safe_get("https://api.alpaca.markets/v2/account")
    assert g.calls == []


def test_stale_alpaca_trade_falls_through(fake, monkeypatch):
    from arena import data
    now = pd.Timestamp.now(tz="UTC")
    fresh, stale = (now - pd.Timedelta(minutes=5)).isoformat(), (now - pd.Timedelta(hours=3)).isoformat()
    no_quote = {"bp": 0, "ap": 0}
    fake(Resp(200, body={
        "AAA": {"latestQuote": no_quote, "latestTrade": {"p": 10.0, "t": fresh}},
        "BBB": {"latestQuote": no_quote, "latestTrade": {"p": 20.0, "t": stale}},
        "CCC": {"latestQuote": {"bp": 29.99, "ap": 30.01}, "latestTrade": {"p": 1.0, "t": stale}},
    }), Resp(200, body={"snapshots": {
        "BTC/USD": {"latestTrade": {"p": 50000.0, "t": fresh}},
        "ETH/USD": {"latestTrade": {"p": 3000.0, "t": stale}},
    }}))
    monkeypatch.setattr(data.config, "sym_info", lambda s: {"class": "crypto" if s.endswith("-USD") else "stock"})
    out = data._alpaca_quotes(["AAA", "BBB", "CCC", "BTC-USD", "ETH-USD"], {"APCA-API-KEY-ID": "x"})
    assert out == {"AAA": 10.0, "CCC": 30.0, "BTC-USD": 50000.0}

    monkeypatch.setattr(data, "_alpaca_headers", lambda: {"APCA-API-KEY-ID": "x"})
    monkeypatch.setattr(data, "_alpaca_quotes", lambda syms, hdr: out)
    monkeypatch.setattr(data, "_yahoo_quotes", lambda syms: {s: 7.0 for s in syms})
    prices, src = data.live_quotes(["AAA", "BBB", "CCC", "BTC-USD", "ETH-USD"])
    assert prices["BBB"] == 7.0 and prices["ETH-USD"] == 7.0 and src == "alpaca+yahoo"


def test_fresh_trade_price_edges():
    from arena.data import _fresh_trade_price as f
    now = pd.Timestamp("2026-12-21T15:00:00Z")
    assert f({"p": 5, "t": "2026-12-21T14:31:00.123456789Z"}, now) == 5.0
    assert f({"p": 5, "t": "2026-12-21T14:29:00Z"}, now) == 0.0
    assert f({"p": 5}, now) == 0.0 and f({"p": 5, "t": "junk"}, now) == 0.0
