"""Research 19 (Dec 29): the history download visits the series Crystal Ball bets on live first."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _mod():
    spec = importlib.util.spec_from_file_location("fetch_kalshi", ROOT / "scripts" / "fetch_kalshi.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_priority_series_come_first_and_nothing_is_lost():
    fk = _mod()
    api = {"KXRAIN": "Climate and Weather", "KXNBAGAME": "Sports", "KXFEATURE": "Entertainment", "KXNFLSPREAD": "Sports"}
    out = fk.ordered_series(api)
    assert list(out) == ["KXNFLSPREAD", "KXNBAGAME", "KXRAIN", "KXFEATURE"]
    assert out == api
