"""Texts as Revit stored them before 2018: runs with no RTF, and title blocks that keep their places alone."""
from types import SimpleNamespace as NS

from rvt_prt.elements import families, titleblock


def run(text, effects=0):
    return {"m_text": text, "m_dwMask": 7, "m_dwEffects": effects}


def test_runs_read_as_lines():
    lines = titleblock.fragment_lines([run("Consultant\rAddress\r\nPhone")])
    assert [line[0] for line in lines] == ["Consultant", "Address", "Phone"]
    assert all(len(line) == 7 and line[1:] == (False, False, 0, 0, None, False) for line in lines)


def test_a_runs_style_is_its_effects():
    (text, bold, italic, _in, _first, runs, under), = titleblock.fragment_lines([run("PIPING", 1 | 4)])
    assert (text, bold, italic, runs, under) == ("PIPING", True, False, None, True)
    (text, bold, _italic, _in, _first, runs, under), = titleblock.fragment_lines([run("A ", 1), run("b", 2)])
    assert (text, bold, runs, under) == ("A b", True, [("A ", True, False), ("b", False, True)], False)


def test_a_title_blocks_empty_texts_take_their_familys_words(monkeypatch):
    note = lambda x, text, param=None: NS(origin=(x, 1.0, 0.0), lines=[(text, False, False)], param=param)
    monkeypatch.setattr(families, "family_texts", lambda path, fam: [note(0.5, "Scale"), note(0.7, "label", 9), note(0.9, "x"), note(0.9, "y")])
    texts = [NS(origin=(x, 1.0), lines=lines) for x, lines in ((0.5001, []), (0.7, []), (0.9, []), (0.5, [("Date", False, False)]))]
    titleblock._fill_texts("model.rvt", NS(texts=texts), 3)
    assert [t.lines and t.lines[0][0] for t in texts] == ["Scale", [], [], "Date"]  # a label is not a text; two at a place tell nothing
