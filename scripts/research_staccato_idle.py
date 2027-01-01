import copy, sys, itertools
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np
from arena import backtest as bt, config
from arena import season as seasons
from arena.backtest import Sim, load_panel
cfg = config.arena(); cash = cfg["starting_cash"]; panel = load_panel()
rules = seasons.load(cfg["default_season"]).get("rules"); base = config.strategies()["aggressive"]
variants = [("today", {})]
for g, idle, slots, er in itertools.product((1.6, 2.0), ("QQQ", "QLD"), (3, 2), (5, 10)):
    ch = {"max_gross": g, "idle": idle, "slots": slots, "entry_rsi": er}
    if ch != {"max_gross": 1.6, "idle": "QQQ", "slots": 3, "entry_rsi": 5}:
        variants.append((f"gross {g} idle {idle} slots {slots} rsi<{er}", ch))
for name, ch in variants:
    p = copy.deepcopy(base); p.update(ch)
    sim = Sim(panel, p, rules)
    rows = bt.window_rows(sim, None, cash, bt.window_starts(sim))
    out = []
    for f in (lambda r: r["start"] < "2020", lambda r: r["start"] >= "2020"):
        at = np.array([r["after_tax"] for r in rows if f(r)])
        out.append(f"med ${np.median(at):,.0f} >115K {np.mean(at>115000):5.1%} >120K {np.mean(at>120000):5.1%} p10 ${np.percentile(at,10):,.0f}")
    print(f"{name:40} | {out[0]} || {out[1]}", flush=True)
