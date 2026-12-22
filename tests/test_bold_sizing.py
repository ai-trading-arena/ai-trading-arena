"""Moonshot's bold-play sizing of the call-option slice (research 02)."""
from arena.strategies import apply_bold_sizing

OPT = "NVDA 2027-01-22 C 150"
P = {"options": {"premium_frac": 0.5, "bold": {"ref": 4.0, "power": 0.5, "min": 0.1, "max": 0.8}}}


def _tgt():
    return {"NVDA": 0.5, OPT: 0.5, "_roll": True}


def test_far_from_goal_bets_more_and_near_goal_bets_less():
    far = apply_bold_sizing(_tgt(), 100_000, 1_000_000, P)      # needs 9x: 0.5 * (9/4)^0.5 = 0.75
    near = apply_bold_sizing(_tgt(), 900_000, 1_000_000, P)     # needs +11%: clipped to the 0.1 floor
    assert abs(far[OPT] - 0.75) < 1e-9 and abs(far["NVDA"] - 0.25) < 1e-9
    assert abs(near[OPT] - 0.1) < 1e-9 and abs(near["NVDA"] - 0.9) < 1e-9
    assert far["_roll"] is True


def test_never_above_max_and_total_kept():
    out = apply_bold_sizing(_tgt(), 10_000, 1_000_000, P)
    assert abs(out[OPT] - 0.8) < 1e-9
    assert abs(sum(v for k, v in out.items() if not k.startswith("_")) - 1.0) < 1e-9


def test_off_between_rolls_without_knob_or_goal():
    t = {"NVDA": 0.5, OPT: 0.5, "_roll": False}
    assert apply_bold_sizing(t, 100_000, 1_000_000, P) is t
    t = _tgt()
    assert apply_bold_sizing(t, 100_000, 1_000_000, {"options": {"premium_frac": 0.5}}) is t
    assert apply_bold_sizing(t, 100_000, None, P) is t
