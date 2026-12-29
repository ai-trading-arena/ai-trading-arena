"""Markdown tables for research/22-p09-option-structures.md from research/22-p09-results.json.

    python scripts/research_p09_structures.py     # the runs (about 20 minutes on 4 cores; data/cache/p09-results.json)
    python scripts/research_p09_tables.py         # prints the tables
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from arena import taxes  # noqa: E402

RES = Path(__file__).resolve().parents[1] / "data" / "cache" / "p09-results.json"
CASH = 100_000.0


def pct(x: float, dp: int = 0) -> str:
    return f"{x * 100:+.{dp}f}%"


def share(x: float) -> str:
    return f"{x * 100:.0f}%"


def stats(r: np.ndarray, under: np.ndarray) -> list[str]:
    flat = np.abs(under) <= 0.03
    return [pct(np.median(r)), pct(np.percentile(r, 75)), pct(np.percentile(r, 90)), pct(np.percentile(r, 95)),
            share(np.mean(r > 0.25)), share(np.mean(r > 0.50)), share(np.mean(r > 1.0)), share(np.mean(r < -0.5)),
            pct(np.mean(r[flat])) if flat.any() else "n/a"]


HEAD = ("| Structure | Median | 75th | 90th | 95th | >+25% | >+50% | >+100% | Lose >50% | Avg if flat (+/-3%) |"
        " Beats p09 now | Beats median entry | Beats best entry |")
SEP = "|" + "---|" * 13


def main() -> None:
    d = json.loads(RES.read_text())
    n = len(d["days"])
    league = {k: np.array([w["after_tax"] for w in v]) / CASH - 1 for k, v in d["league"].items()}
    L = np.vstack([league[k] for k in sorted(league)])
    med_entry, best_entry = np.median(L, axis=0), L.max(axis=0)

    def beats(at: np.ndarray) -> list[str]:
        return [share(np.mean(at > league["p09"])), share(np.mean(at > med_entry)), share(np.mean(at > best_entry))]

    def after_tax_direct(r: np.ndarray) -> np.ndarray:
        return np.array([(CASH * x - taxes.estimate(CASH * x)["total"]) / CASH for x in r])

    print(f"Windows: {n}, first start {d['days'][0]}, last end {d['ends'][-1]}\n")
    for u in ("SMH", "QQQ", "TLT"):
        under = np.array(d["under"][u])
        for size, label in (("pure", "98% of the account in the structure"), ("40", "40% in the structure, 60% BIL")):
            for dte in (120, 90, 150, 180):
                keys = [k for k in d["runs"] if k.startswith(u + "|") and k.endswith(f"|{dte}|{size}")]
                if not keys:
                    continue
                print(f"\n#### {u}, {dte} days to expiry, {label}\n")
                print(HEAD)
                print(SEP)
                for k in keys:
                    rows = d["runs"][k]
                    r = np.array([w["pretax"] for w in rows]) / CASH - 1
                    at = np.array([w["after_tax"] for w in rows]) / CASH - 1
                    print("| " + " | ".join([k.split("|")[1]] + stats(r, under) + beats(at)) + " |")
                if dte == 120:
                    for sym in ([u] + {"SMH": ["SOXL"], "QQQ": ["TQQQ"], "TLT": []}[u]):
                        rows = d["etf"][sym]
                        r = np.array([w["pretax"] for w in rows]) / CASH - 1
                        at = np.array([w["after_tax"] for w in rows]) / CASH - 1
                        print("| " + " | ".join([f"{sym} held (engine)"] + stats(r, under) + beats(at)) + " |")
                    if u != "TLT":
                        for lev in (2, 3):
                            r = np.array(d["etf"][f"synthetic {lev}x {u}"])
                            print("| " + " | ".join([f"synthetic {lev}x {u} (labeled: built from {u})"]
                                                    + stats(r, under) + beats(after_tax_direct(r))) + " |")
    if "doc" in d:
        print("\n#### Sensitivity: documented 2% / $0.02 half-spread instead of the engine's 5 bp (120 days, 98%)\n")
        print("| Structure | Median, engine | Median, documented spread | >+50%, engine | >+50%, documented |")
        print("|---|---|---|---|---|")
        for k in d["doc"]:
            if not k.endswith("|pure"):
                continue
            a = np.array([w["pretax"] for w in d["runs"][k]]) / CASH - 1
            b = np.array([w["pretax"] for w in d["doc"][k]]) / CASH - 1
            print(f"| {k.split('|')[0]} {k.split('|')[1]} | {pct(np.median(a), 1)} | {pct(np.median(b), 1)} | "
                  f"{share(np.mean(a > .5))} | {share(np.mean(b > .5))} |")

        print("\n#### Execution cost to open (120 days, $98,000 premium budget; averages over all windows)\n")
        print("| Structure | Legs | Contracts per leg | Net premium | Engine: half-spread $ | Fees $ | Engine total, % of premium |"
              " Documented half-spread $ | Documented total, % of premium |")
        print("|---|---|---|---|---|---|---|---|---|")
        for k in d["doc"]:
            if not k.endswith("|pure"):
                continue
            a, b = d["runs"][k], d["doc"][k]
            prem = np.mean([w["premium"] for w in a])
            legs = int(np.median([w["legs"] for w in a]))
            ctr = np.mean([w["contracts"] for w in a]) / max(legs, 1)
            slip, fees = np.mean([w["slip"] for w in a]), np.mean([w["fees"] for w in a])
            slip_d, fees_d = np.mean([w["slip"] for w in b]), np.mean([w["fees"] for w in b])
            print(f"| {k.split('|')[0]} {k.split('|')[1]} | {legs} | {ctr:,.0f} | ${prem:,.0f} | ${slip:,.0f} | ${fees:,.0f} | "
                  f"{(slip + fees) / prem * 100:.2f}% | ${slip_d:,.0f} | {(slip_d + fees_d) / prem * 100:.2f}% |")

    print("\n#### League entries over the same windows (after tax, the League's score)\n")
    print("| Entry | Median | 90th | >+25% | Lose >50% |")
    print("|---|---|---|---|---|")
    for k in sorted(league):
        r = league[k]
        print(f"| {k} | {pct(np.median(r))} | {pct(np.percentile(r, 90))} | {share(np.mean(r > .25))} | {share(np.mean(r < -.5))} |")

    print("\n#### Synthetic check: synthetic 3x vs the real 3x fund, same windows\n")
    for base, real in (("QQQ", "TQQQ"), ("SMH", "SOXL")):
        s = np.array(d["etf"][f"synthetic 3x {base}"])
        r = np.array([w["pretax"] for w in d["etf"][real]]) / CASH - 1
        print(f"- synthetic 3x {base} vs {real}: median {pct(np.median(s))} vs {pct(np.median(r))}, "
              f"correlation {np.corrcoef(s, r)[0, 1]:.2f}, median gap {pct(np.median(s - r), 1)}")

    print("\n#### By period (120 days, 98%): median 90-day return\n")
    years = np.array([int(x[:4]) for x in d["days"]])
    for k in ("SMH|call 10% ITM|120|pure", "SMH|spread 10% ITM / 20% OTM|120|pure", "QQQ|call 10% ITM|120|pure",
              "QQQ|spread 10% ITM / 20% OTM|120|pure", "TLT|call ATM|120|pure"):
        r = np.array([w["pretax"] for w in d["runs"][k]]) / CASH - 1
        a, b = r[years < 2020], r[years >= 2020]
        print(f"- {k.split('|')[0]} {k.split('|')[1]}: 2014-2019 starts {pct(np.median(a))} (n={len(a)}), "
              f"2020 on {pct(np.median(b))} (n={len(b)})")


if __name__ == "__main__":
    main()
