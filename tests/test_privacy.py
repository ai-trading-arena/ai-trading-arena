from arena import privacy

LIST = "Zebulon\nMaple Creek, Quill\n x \n"


def test_words_parsing_skips_blanks_and_one_letter():
    assert privacy.words(LIST) == ["Maple Creek", "Zebulon", "Quill"]


def test_whole_word_any_case_and_phrase_variants():
    pat = privacy.pattern(privacy.words(LIST))
    text = "ok line\nGo zebulon!\nmaple creek elementary\nquillon is fine\nMaple-Creek\nquill_size = 3"
    assert privacy.scan_text(text, pat) == [2, 3, 5]


def test_scan_files_reports_location_not_word(tmp_path, capsys, monkeypatch):
    (tmp_path / "a.json").write_text('{"name": "Bitcoin Betty"}\n{"name": "Zebulon"}\n')
    (tmp_path / "card.png").write_bytes(b"\x89PNG Zebulon")
    (tmp_path / "app.js").write_text("const Zebulon = 1;")
    monkeypatch.setenv("PRIVATE_WORDS", LIST)
    assert privacy.main([str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert "a.json:2" in out and "Zebulon" not in out and "png" not in out and "app.js" not in out


def test_unset_list_passes(monkeypatch, capsys):
    monkeypatch.delenv("PRIVATE_WORDS", raising=False)
    assert privacy.main(["."]) == 0
