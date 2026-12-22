import codecs
import html
import json

from arena import privacy


def w(s: str) -> str:
    """Made-up test words are stored rot13 so the guard's own scan of this file never finds them."""
    return codecs.decode(s, "rot13")


W_Z, W_Q, W_QL, W_M = w("Mrohyba"), w("Dhvkivyyr"), w("Dhvyy"), w("Zncyr Perrx")  # all made up
W_Z_ACCENT = W_Z[0] + "\u00e9" + W_Z[2:]      # with an accent on the e
W_OQ = "O'" + w("Dhvkyrl")                   # an apostrophe name, made up
LIST = f"{W_Z}\n{W_M}, {W_QL}\n x \n"


def test_words_parsing_skips_blanks_and_one_letter():
    assert privacy.words(LIST) == [W_M, W_Z, W_QL]


def test_whole_word_any_case_and_phrase_variants():
    pat = privacy.pattern(privacy.words(LIST))
    m1, m2 = W_M.split()
    text = (f"ok line\nGo {W_Z.lower()}!\n{W_M.lower()} elementary\n{W_QL.lower()}on is fine\n"
            f"{m1}-{m2}\n{W_QL.lower()}_size = 3")
    assert privacy.scan_text(text, pat) == [2, 3, 5]


def test_scan_files_reports_location_not_word(tmp_path, capsys, monkeypatch):
    (tmp_path / "a.json").write_text(f'{{"name": "Bitcoin Betty"}}\n{{"name": "{W_Z}"}}\n')
    (tmp_path / "card.png").write_bytes(b"\x89PNG " + W_Z.encode())
    (tmp_path / "app.js").write_text(f"const {W_Z.lower()} = 1;")  # lower case in code is not a hit
    monkeypatch.setenv("PRIVATE_WORDS", LIST)
    assert privacy.main([str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert "a.json:2" in out and W_Z not in out and "png" not in out and "app.js" not in out


def test_unset_list_passes(monkeypatch, capsys):
    monkeypatch.delenv("PRIVATE_WORDS", raising=False)
    assert privacy.main(["."]) == 0


def test_json_escaped_accented_word_caught():
    pat = privacy.pattern(privacy.words(f"{W_Z_ACCENT}\n{W_Q}"))
    text = json.dumps({"name": W_Z_ACCENT}) + "\n" + json.dumps({"a": f"x\n{W_Q}", "b": W_Z + "2"})
    assert "\\u00e9" in text  # json.dumps escapes the accent, so raw text alone would miss it
    assert privacy.scan_text(text, pat) == [1, 2]


def test_json_surrogate_pair_escapes_decoded():
    pat = privacy.pattern(privacy.words(W_Q))
    assert privacy._json_unescape('"\\ud83d\\ude00"') == '"\U0001F600"'
    escaped = json.dumps("\U0001F600" + W_Q[0]).strip('"') + "\\u%04x" % ord(W_Q[1]) + W_Q[2:]
    assert W_Q not in escaped
    assert privacy.scan_text(escaped, pat) == [1]


def test_html_escaped_apostrophe_word_caught():
    pat = privacy.pattern(privacy.words(W_OQ))
    card = "<p>" + html.escape(f"Hi {W_OQ}!") + "</p>"
    assert W_OQ not in card  # html.escape turned the apostrophe into an entity
    assert privacy.scan_text(card, pat) == [1]
    assert privacy.scan_text("<p>" + W_OQ.replace("'", "&#39;") + "</p>", pat) == [1]


def test_accent_folded_variants_caught_both_ways():
    wide = "".join(chr(ord(c) + 0xFEE0) for c in W_Q)  # full-width letters, NFKC folds them
    pat = privacy.pattern(privacy.words(f"{W_Z_ACCENT}\n{W_Q}"))
    text = f"{W_Z.upper()}\n{W_Q[:-1]}\u00e9\n{W_Z_ACCENT.lower()}ite\n{wide}"
    assert privacy.scan_text(text, pat) == [1, 2, 4]


def test_txt_and_code_files_scanned_without_printing_word(tmp_path, capsys, monkeypatch):
    (tmp_path / "latest.txt").write_text(f"caption\nGo {W_Z_ACCENT}!\n")
    (tmp_path / "bot.py").write_text(f"x = 1\nNAME = '{W_Q}'\n{W_Q.lower()} = 3\n")
    (tmp_path / "flow.yml").write_text("name: ok\n")
    for d in ("node_modules", "out", "data/insiders", "data/kalshi", "data/history"):
        (tmp_path / d).mkdir(parents=True)
        (tmp_path / d / "f.csv").write_text(W_Q + "\n")
    (tmp_path / "poetry.lock").write_text(W_Q + "\n")
    monkeypatch.setenv("PRIVATE_WORDS", f"{W_Z_ACCENT},{W_Q}")
    assert privacy.main([str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert "latest.txt:2" in out and "bot.py:2" in out
    assert "bot.py:3" not in out  # in code a hit must start with a capital letter
    assert "flow.yml" not in out and ".csv" not in out and ".lock" not in out
    low = privacy.fold(out)
    assert privacy.fold(W_Z) not in low and privacy.fold(W_Q) not in low


def test_folder_and_file_names_are_checked_without_printing_the_path(tmp_path, capsys, monkeypatch):
    """Paths are published too (data branch, website), so a private word in a file or folder name blocks, and
    no message prints that path or the word."""
    m1, m2 = W_M.split()
    (tmp_path / "ok" / f"{W_Z.lower()}_notes").mkdir(parents=True)            # folder name, any case, _ as a break
    (tmp_path / "ok" / f"{W_Z.lower()}_notes" / "a.json").write_text(f'{{"n": "{W_Q}"}}\n')  # content hit inside it
    (tmp_path / "ok" / f"card-{m1.lower()}-{m2.lower()}.png").write_bytes(b"\x89PNG")       # file name, a phrase
    (tmp_path / "ok" / "plain.json").write_text('{"name": "Bitcoin Betty"}\n')
    monkeypatch.setenv("PRIVATE_WORDS", f"{LIST}\n{W_Q}")
    pat = privacy.pattern(privacy.words())
    assert [n for n, _ in privacy.bad_paths(str(tmp_path), pat)] == [1, 3]   # sorted: card-..., plain.json, then the folder's a.json
    assert privacy.main([str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert out.count("file or folder name under") == 2 and "(path #1)" in out and "(path #3)" in out
    low = out.lower()
    assert W_Z.lower() not in low and m1.lower() not in low and W_Q.lower() not in low and "a.json" not in low

    assert privacy.main(["--redact", str(tmp_path)]) == 1                     # a name can't be hidden: fail, change nothing
    out = capsys.readouterr().out.lower()
    assert W_Z.lower() not in out and m1.lower() not in out and "hidden:" not in out
    assert W_Q in (tmp_path / "ok" / f"{W_Z.lower()}_notes" / "a.json").read_text()


def test_ordinary_names_pass_and_part_words_do_not_match(tmp_path, capsys, monkeypatch):
    (tmp_path / "seasons" / "s1" / "state").mkdir(parents=True)
    (tmp_path / "seasons" / "s1" / "state" / "p01.json").write_text("{}\n")
    (tmp_path / f"{W_QL.lower()}on.json").write_text("{}\n")                 # the word inside a longer word: fine
    monkeypatch.setenv("PRIVATE_WORDS", LIST)
    assert privacy.bad_paths(str(tmp_path), privacy.pattern(privacy.words())) == []
    assert privacy.main([str(tmp_path)]) == 0 and privacy.main(["--redact", str(tmp_path)]) == 0
    one = tmp_path / f"{W_Z}.txt"                                              # a single file given as the root
    one.write_text("fine\n")
    assert privacy.main([str(one)]) == 1 and W_Z.lower() not in capsys.readouterr().out.lower()
