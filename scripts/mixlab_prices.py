"""Build prices.json for the private "Mix lab" claude.ai page (owner-approved Control room proposal P-20261221-4,
option B). Same weekly closes as the dashboard's recipe_prices.json, plus plain-English names.

Usage: python scripts/mixlab_prices.py OUT_DIR   (then publish OUT_DIR/prices.json beside tools/mixlab/index.html)
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from arena import config, site  # noqa: E402


def main(out_dir: str) -> None:
    rp = site.recipe_prices()
    info = json.loads((config.ROOT / "config" / "symbol_info.json").read_text())
    rp["names"] = {s: info[s] for s in rp.get("series", {}) if s in info}
    out = Path(out_dir) / "prices.json"
    out.write_text(json.dumps(rp, separators=(",", ":")))
    print(f"wrote {out} ({out.stat().st_size // 1024} KB, {len(rp.get('series', {}))} symbols, through {rp['dates'][-1]})")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
