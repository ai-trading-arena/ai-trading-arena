"""Fail the build if anything could place a real trade or move real money."""
import re
from pathlib import Path

import pytest

from arena import safety

ROOT = Path(__file__).resolve().parents[1]
CODE = [p for p in ROOT.rglob("*.py") if ".venv" not in p.parts and p.name != "safety.py" and "tests" not in p.parts]


def test_trading_endpoints_refused():
    for url in ["https://api.alpaca.markets/v2/orders", "https://paper-api.alpaca.markets/v2/orders",
                "https://data.alpaca.markets/v2/orders", "https://api.coinbase.com/v2/accounts"]:
        with pytest.raises(safety.SafetyViolation):
            safety.check_url(url)


def test_market_data_allowed():
    assert safety.check_url("https://data.alpaca.markets/v2/stocks/snapshots")
    assert safety.check_url("https://data.alpaca.markets/v1/event_contracts/quotes")
    assert safety.check_url("https://api.elections.kalshi.com/trade-api/v2/markets")


def test_prediction_market_orders_refused():
    import pytest
    for url in ("https://api.elections.kalshi.com/trade-api/v2/portfolio/orders",
                "https://api.elections.kalshi.com/trade-api/v2/portfolio/balance",
                "https://paper-api.alpaca.markets/v2/orders"):
        with pytest.raises(safety.SafetyViolation):
            safety.check_url(url)


def test_no_trading_hosts_or_sdks_in_code():
    hosts = "|".join(re.escape(h) for h in safety.FORBIDDEN_HOSTS)
    mods = "|".join(re.escape(m) for m in safety.FORBIDDEN_MODULES)
    for p in CODE:
        src = p.read_text()
        assert not re.search(hosts, src), f"{p} mentions a trading endpoint"
        assert not re.search(rf"^\s*(import|from)\s+({mods})\b", src, re.M), f"{p} imports a trading SDK"


def test_requirements_have_no_broker_sdk():
    req = (ROOT / "requirements.txt").read_text().lower()
    for bad in ("alpaca-trade-api", "alpaca-py", "ib_insync", "ibapi", "robin_stocks", "ccxt", "schwab", "tastytrade"):
        assert bad not in req


def test_only_allowlisted_urls_in_code():
    for p in CODE:
        for url in re.findall(r"https?://[^\s\"')]+", p.read_text()):
            host = re.sub(r"^https?://", "", url).split("/")[0]
            assert host in safety.ALLOWED_HOSTS or host.endswith("github.com"), f"{p}: unexpected host {host}"
