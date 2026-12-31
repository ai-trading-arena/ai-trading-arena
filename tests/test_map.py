"""Consistency across what we publish (owner, Dec 30: "I can't be the one trying to keep things consistent").
docs/MAP.md lists every place a fact shows up; these tests catch the drifts a change most often leaves behind."""
import json
import re

from arena import config

ROOT = config.ROOT


def _season1():
    return json.loads((config.CONFIG_DIR / "seasons" / "season-1.json").read_text())["competitors"]


def test_charter_goals_match_season_1():
    charters = json.loads((config.CONFIG_DIR / "charters.json").read_text())
    for cid, comp in _season1().items():
        if cid in charters and "goal" in charters[cid]:
            assert charters[cid]["goal"] == comp.get("goal"), cid


def test_architecture_table_lists_every_season_1_bot_with_its_goal():
    doc = (ROOT / "docs" / "ARCHITECTURE.md").read_text()
    table = doc[doc.index("| Competitor | Goal"):]
    table = table[:table.index("\n\n")]
    rows = {r.split("|")[1].strip().strip("*"): r.split("|")[2] for r in table.splitlines()[2:]}
    for cid, comp in _season1().items():
        if comp.get("benchmark") or cid == "sp500":
            continue
        assert comp["name"] in rows, f"{comp['name']} is missing from the Season 1 table in docs/ARCHITECTURE.md"
        cell = rows[comp["name"]]
        first = re.search(r"\$([\d,]+)", cell)
        if comp.get("goal"):
            assert first and int(first.group(1).replace(",", "")) == comp["goal"], (comp["name"], cell)
        else:
            assert not first, (comp["name"], cell)


def test_rival_names_are_current_in_the_rivalry_skill_and_map():
    cfg = json.loads((config.CONFIG_DIR / "rivals.json").read_text())
    names = [r["name"] for r in cfg["rivals"]] + [r["name"] for r in cfg.get("pending_rivals", [])]
    skill = (ROOT / ".claude" / "skills" / "arena-rivalry" / "SKILL.md").read_text()
    desc = skill.split("\n")[2]
    found = set(re.search(r"rival AI arenas \(([^)]*)\)", desc).group(1).split(", "))
    assert found == set(names), f"arena-rivalry's description names {sorted(found)}, config/rivals.json has {names}"
    doc = (ROOT / "docs" / "MAP.md").read_text()
    for n in names + [cfg["our_name"]]:
        assert n in doc, f"docs/MAP.md doesn't mention {n}"


def test_map_names_every_private_page_the_skills_use():
    doc = (ROOT / "docs" / "MAP.md").read_text()
    skills = " ".join(p.read_text() for p in (ROOT / ".claude" / "skills").glob("*/SKILL.md"))
    for title in set(re.findall(r'private "([A-Z][^"]{2,40})"', skills)) | {"Opus Capital war room"}:
        assert title in doc, f"docs/MAP.md doesn't list the private page {title!r}"


def test_map_has_no_private_links():
    doc = (ROOT / "docs" / "MAP.md").read_text()
    assert "claude.ai/artifact" not in doc and not re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-", doc)


# Old bot names (renamed by the owner): Dec 28 Claude's Pick to Magnum Opus; Dec 31 Aggressive to Staccato, Steady to
# Tempo, Cautious to Harmony. A user-facing file may mention one only as history ("formerly", "then called").
RETIRED = ("Aggressive", "Steady", "Cautious", "Claude's Pick")
HISTORY = re.compile(r"(formerly|then called|then |Formerly)[^.]{0,20}$")


def test_no_retired_bot_name_in_what_users_read():
    files = [ROOT / "config" / f for f in ("personalities.json", "charters.json")] + \
            [ROOT / "reports" / f for f in ("bot_notes.json", "changes.json", "practice_wrapup.json")] + \
            [ROOT / "config" / "seasons" / "season-1.json", ROOT / "docs" / "ARCHITECTURE.md"] + \
            sorted((ROOT / "dashboard" / "js").glob("*.js")) + [ROOT / "dashboard" / "index.html"]
    bad = []
    for f in files:
        for i, line in enumerate(f.read_text().splitlines(), 1):
            if line.lstrip().startswith("//"):
                continue   # code comments may keep history
            for name in RETIRED:
                for m in re.finditer(r"\b" + re.escape(name) + r"(?! hands| and slow| is now)\b", line):
                    if not HISTORY.search(line[:m.start()]) and "(" + name not in line[max(0, m.start() - 1):m.start() + len(name)]:
                        bad.append(f"{f.relative_to(ROOT)}:{i}: {name}")
    assert not bad, "retired bot names still shown: " + "; ".join(bad[:10])
