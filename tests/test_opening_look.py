"""scripts/opening_look.py (Jan 1): the opening-morning rehearsal. The full run needs a data-branch checkout and a
browser (about 5 minutes), so it is run by hand before a season starts; these check its parts that need neither."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import opening_look  # noqa: E402


def test_without_a_store_it_prints_its_usage(capsys):
    assert opening_look.main([]) == 2
    assert "opening_look.py <store>" in capsys.readouterr().out


def test_it_flags_the_words_a_broken_page_shows():
    assert opening_look.BAD.search("Week 1 of 13\nnull\nCategory crowns")
    assert opening_look.BAD.search("$NaN")
    assert not opening_look.BAD.search("Nullify the stop. Annulled. Undefinedness")
