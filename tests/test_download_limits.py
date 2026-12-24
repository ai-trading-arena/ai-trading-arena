"""Outside downloads stop on time and on size (security scan L1 and L2, Dec 24).

L1: a rival's server that drips a byte now and then never trips requests' per-read timeout, so the rival download
also stops at its own time limit, the shared rival budget and the tick's deadline (a real local slow server here).
L2: Kalshi responses are read in pieces and refused past kalshi.MAX_BYTES, as an error its callers already handle.
"""
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from arena import kalshi, rivals, safety, tickctx

QX = "https://qxteam.github.io/arena/"


class _Drip(BaseHTTPRequestHandler):
    """Promises a small JSON file and sends one byte every 50 ms, for as long as anyone listens."""

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", "100000")
        self.end_headers()
        try:
            for _ in range(2000):
                self.wfile.write(b" ")
                self.wfile.flush()
                time.sleep(0.05)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def log_message(self, *a):
        pass


@pytest.fixture
def slow_server(monkeypatch):
    """safe_get answers from a local slow-drip server (a real streamed urllib3 response, as requests would give)."""
    import urllib3
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Drip)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    pool = urllib3.PoolManager()

    class Resp:
        def __init__(self, raw):
            self.raw, self.status_code, self.closed = raw, raw.status, False

        def iter_content(self, n):   # as requests does it
            yield from self.raw.stream(n, decode_content=True)

        def close(self):
            self.closed = True
            self.raw.close()   # drop the socket, so the slow server stops too

    made = []

    def fake(url, rival_hosts=frozenset(), timeout=None, **kw):
        safety.check_url(url, rival_hosts)
        raw = pool.request("GET", f"http://127.0.0.1:{srv.server_address[1]}/", preload_content=False,
                           timeout=urllib3.Timeout(connect=2, read=timeout))
        made.append(Resp(raw))
        return made[-1]
    monkeypatch.setattr(safety, "safe_get", fake)
    yield made
    srv.shutdown()
    srv.server_close()


def test_slow_drip_rival_stops_at_its_time_limit(slow_server):
    t0 = time.monotonic()
    with pytest.raises(TimeoutError):
        rivals._get_json(QX + "data/summary.json", "qxteam.github.io", timeout=0.6)
    assert time.monotonic() - t0 < 3 and slow_server[0].closed   # before: about 100 s (a byte every 50 ms)


def test_slow_drip_rival_stops_at_the_shared_budget(slow_server):
    get = rivals.Budget(1.5)
    t0 = time.monotonic()
    team = rivals.fetch_team({"name": "Qxteam", "scoreboard_url": QX}, get=get)
    assert team["error"] == "down" and time.monotonic() - t0 < 4
    with pytest.raises(TimeoutError):
        get(QX + "data/summary.json", "qxteam.github.io")   # the budget is spent: no further request
    assert len(slow_server) == 1


def test_slow_drip_rival_stops_at_the_tick_deadline(slow_server):
    tickctx.start(0.5)
    try:
        t0 = time.monotonic()
        with pytest.raises(TimeoutError):
            rivals._get_json(QX + "data/summary.json", "qxteam.github.io")   # its own limit would be 10 s
        assert time.monotonic() - t0 < 3
    finally:
        tickctx.stop()


# ---- Kalshi response size cap ----

class _Raw:
    def __init__(self, chunks):
        self.chunks = iter(chunks)

    def read1(self, n, decode_content=True):
        return next(self.chunks, b"")


class _KResp:
    status_code, headers = 200, {}

    def __init__(self, chunks):
        self.raw, self.closed = _Raw(chunks), False

    def raise_for_status(self):
        pass

    def close(self):
        self.closed = True


def _endless(piece: bytes):
    while True:
        yield piece


def test_kalshi_reads_a_normal_response_in_pieces(monkeypatch):
    made = []
    monkeypatch.setattr(kalshi, "safe_get", lambda url, **kw: made.append((kw, _KResp([b'{"markets": [', b'], "cursor": ""}']))) or made[-1][1])
    monkeypatch.setattr(kalshi.time, "sleep", lambda s: None)
    assert kalshi._get("/markets") == {"markets": [], "cursor": ""}
    assert made[0][0]["stream"] is True and made[0][1].closed


def test_kalshi_refuses_an_oversized_response(monkeypatch):
    r = _KResp(_endless(b" " * (1 << 20)))
    monkeypatch.setattr(kalshi, "safe_get", lambda url, **kw: r)
    with pytest.raises(ValueError, match="larger than"):
        kalshi._get("/markets")
    assert r.closed


def test_kalshi_stops_reading_when_the_tick_time_is_spent(monkeypatch):
    r = _KResp(_endless(b" "))
    reading = []
    real_read1 = r.raw.read1
    r.raw.read1 = lambda n, decode_content=True: reading.append(1) or real_read1(n)
    monkeypatch.setattr(kalshi, "safe_get", lambda url, **kw: r)
    monkeypatch.setattr(tickctx, "left", lambda: 0.0 if len(reading) > 3 else 100.0)   # spent while it drips
    with pytest.raises(TimeoutError):
        kalshi._get("/markets")
    assert r.closed and len(reading) == 4


def test_oversized_kalshi_answer_is_a_handled_scan_error(monkeypatch):
    """The sweep's caller treats any error as "no markets" and falls back; an oversized page is such an error."""
    monkeypatch.setattr(kalshi, "safe_get", lambda url, **kw: _KResp(_endless(b" " * (1 << 20))))
    with pytest.raises(ValueError):
        kalshi.closing_soon({"KXQX": "Climate and Weather"}, 1, 2, budget_s=30)
