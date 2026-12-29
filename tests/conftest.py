"""Tests never touch the network (architecture review S7, Dec 23).

A test that quietly reached Kalshi, Yahoo, Alpaca or a rival's site would pass in CI (Actions has network) and turn
red whenever that service is down, which blocks every promotion to `live`. Every test runs with outside requests
refused: requests' Session.send (which safe_get, requests.get and sessions all end in), yfinance's download, and
any socket connection to a non-loopback address (a local web server for the website check still works).

A test that needs an answer installs its own fake, as before (monkeypatch.setattr on requests.get, safety.safe_get,
a module's safe_get, kalshi.series_in and so on): fakes are set after this fixture, so they win.
"""
from __future__ import annotations

import os
import socket
import sys
from pathlib import Path

import pytest

# scripts/ on the import path for every test (dry_run, release_check, family_card ...): one line here instead of
# one in each test file (Dec 29 cleanup).
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))


# CI runs the suite on every core with pytest-xdist (`-n auto --dist loadgroup`, performance scan P3, Dec 24); a plain
# `python -m pytest -q` still runs it in one process. The longest tests go first, so no worker starts one of them
# last and leaves the others idle; tests that share a module-scoped fixture carry `xdist_group` so it is built once.
_LONGEST_FIRST = ("test_season_walk.py", "test_reset_rehearsal.py", "test_opening_week.py", "test_insider_data.py",
                  "test_release_check.py", "test_engine.py", "test_opening_day.py", "test_latest_targets.py")


def pytest_configure(config):
    config.addinivalue_line("markers", "xdist_group(name): run these tests on one xdist worker (shared fixture)")


def pytest_collection_modifyitems(config, items):
    if not os.environ.get("PYTEST_XDIST_WORKER"):   # only in parallel runs: the serial order stays as it was
        return
    rank = {name: i for i, name in enumerate(_LONGEST_FIRST)}
    items.sort(key=lambda it: rank.get(it.path.name, len(rank)))   # stable: the same order on every worker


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


@pytest.fixture(autouse=True)
def _no_real_roster(monkeypatch, tmp_path_factory):
    """Tests never read The League's real roster (config/league_roster.json, owner decision Dec 25): every season's
    roster_file points at a file that does not exist (no League players), so the outcome never depends on who is in
    the League. A test that needs players sets ARENA_ROSTER_FILE to its own file (dry_run.roster_file(text))."""
    monkeypatch.setenv("ARENA_ROSTER_FILE", str(tmp_path_factory.getbasetemp() / "no-league-roster.json"))
