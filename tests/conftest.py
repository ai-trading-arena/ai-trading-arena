"""Tests never touch the network (architecture review S7, Dec 23).

A test that quietly reached Kalshi, Yahoo, Alpaca or a rival's site would pass in CI (Actions has network) and turn
red whenever that service is down, which blocks every promotion to `live`. Every test runs with outside requests
refused: requests' Session.send (which safe_get, requests.get and sessions all end in), yfinance's download, and
any socket connection to a non-loopback address (a local web server for the website check still works).

A test that needs an answer installs its own fake, as before (monkeypatch.setattr on requests.get, safety.safe_get,
a module's safe_get, kalshi.series_in and so on): fakes are set after this fixture, so they win.
"""
from __future__ import annotations

import socket

import pytest


class NetworkBlocked(RuntimeError):
    """A test tried to reach the network without installing a fake."""


def _refuse(what: str):
    def refuse(*args, **kwargs):
        raise NetworkBlocked(f"tests must not use the network ({what}); install a fake with monkeypatch instead")
    return refuse


_real_connect, _real_connect_ex = socket.socket.connect, socket.socket.connect_ex


def _local(sock, address) -> bool:
    if sock.family == getattr(socket, "AF_UNIX", None):
        return True
    host = address[0] if isinstance(address, tuple) else address
    return str(host) in ("127.0.0.1", "::1", "localhost") or str(host).startswith("127.")


def _guarded_connect(self, address):
    if not _local(self, address):
        raise NetworkBlocked(f"tests must not use the network (socket to {address!r}); install a fake instead")
    return _real_connect(self, address)


def _guarded_connect_ex(self, address):
    if not _local(self, address):
        raise NetworkBlocked(f"tests must not use the network (socket to {address!r}); install a fake instead")
    return _real_connect_ex(self, address)


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    import requests
    monkeypatch.setattr(requests.Session, "send", _refuse("requests"))
    monkeypatch.setattr(socket.socket, "connect", _guarded_connect)
    monkeypatch.setattr(socket.socket, "connect_ex", _guarded_connect_ex)
    try:
        import yfinance
        monkeypatch.setattr(yfinance, "download", _refuse("yfinance"))
    except ImportError:   # pragma: no cover - yfinance is in requirements.txt
        pass
    # Rival scoreboards are only fetched when RIVALS_FETCH=1 (set by the workflows), never in tests.
    monkeypatch.delenv("RIVALS_FETCH", raising=False)
    # A tick's time budget (arena.tickctx) must not outlive the test that started it: a later test would see an
    # expired deadline and skip its Kalshi or rival requests.
    from arena import tickctx
    tickctx.stop()
    yield
    tickctx.stop()
