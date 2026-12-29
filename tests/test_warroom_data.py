"""scripts/warroom_data.py (the private war room's numbers): runs on a practice store, and a rival bot that was
renamed or moved cups keeps one line in the daily history (Dec 29: "AI & Tech Leaders" became a second line)."""
import csv
import json

import dry_run
import warroom_data


def test_builds_every_file_and_relabels_a_renamed_rival(tmp_path, monkeypatch):
    store = tmp_path / "store"
    monkeypatch.setenv("ARENA_ROSTER_FILE", dry_run.roster_file())
    dry_run.run(str(store), days=1)
    site = store / "site"
    rival = {"name": "Qxrival", "starting_cash": 100000.0, "start": "2026-12-21", "official": False,
             "bots": [{"id": "qa", "slot": "steady", "name": "Qx New Name", "bucket": "real_money", "at": 100500.0, "r": 0.005},
                      {"id": "sp", "slot": "sp500", "name": "S&P 500", "at": 100100.0, "r": 0.001, "benchmark": True}]}
    (site / "rivals.json").write_text(json.dumps({"teams": [rival], "fetched_at": "2026-12-29T12:00:00+00:00", "rule": "cup"}))
    out = tmp_path / "out"
    out.mkdir()
    with open(out / "curve.csv", "w", newline="") as f:   # yesterday's row, under the bot's old name and cup
        w = csv.writer(f)
        w.writerow(["date", "team", "bot", "bucket", "value", "id"])
        w.writerow(["2026-12-22", "Qxrival", "Qx Old Name", "active_alpha", "100200", "qa"])
    warroom_data.build(site, out)
    for name in ("bots", "cup", "curve", "meta", "record"):
        assert (out / f"{name}.csv").exists(), name
    rows = [r for r in csv.DictReader(open(out / "curve.csv")) if r["team"] == "Qxrival" and r["bot"] != "S&P 500"]
    assert {r["bot"] for r in rows} == {"Qx New Name"} and {r["bucket"] for r in rows} == {"real_money"}
    assert len(rows) >= 2   # the kept row plus today's
