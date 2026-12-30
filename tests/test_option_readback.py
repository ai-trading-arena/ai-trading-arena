"""Backlog (Dec 30): the recipe readback states each single option's delta, breakeven and worst and best case."""
from arena import recipe
from arena.data import load_panel


def test_call_and_put_lines():
    p = {"type": "recipe", "holdings": {"SPY": 0.8}, "rebalance": "monthly",
         "option_legs": [{"under": "SPY", "kind": "call", "otm": 0.05, "months": 3, "weight": 0.1},
                         {"under": "QQQ", "kind": "put", "otm": 0.05, "months": 2, "weight": 0.05}]}
    lines = recipe.option_readback(p, load_panel(), 100_000)
    assert len(lines) == 2
    call, put = lines
    assert call.startswith("Call on SPY") and "delta +0." in call and "no limit" in call and "$10,000 paid" in call
    assert put.startswith("Put on QQQ") and "the other way (delta -0." in put and "went to zero" in put
    assert all("—" not in x for x in lines)


def test_spreads_and_plain_recipes_get_no_lines():
    assert recipe.option_readback({"type": "recipe", "holdings": {"SPY": 1.0}}, load_panel(), 100_000) == []
    spread = {"type": "recipe", "holdings": {"SPY": 0.8}, "option_legs": [
        {"under": "SPY", "kind": "call", "otm": 0.0, "months": 2, "weight": 0.05},
        {"under": "SPY", "kind": "call", "otm": 0.05, "months": 2, "side": "sell"}]}
    assert recipe.option_readback(spread, load_panel(), 100_000) == []
