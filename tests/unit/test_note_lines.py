"""Where a text note's lines start and break: tab stops, hanging numbers, and how far a line may run over its box."""
from types import SimpleNamespace

import pytest

from rvt_prt import pdf
from rvt_prt.elements.annotations import TextNote
from rvt_prt.elements.titleblock import alignment, rtf_lines
from rvt_prt.render import annotate
from rvt_prt.render.text import true_len


def _print(monkeypatch, text, lines, width_pt, family="Arial", size=10.0, tab=720, flags=0x2240):
    """[(text, x past the box's left, baseline below its top)] as the note prints."""
    put = []
    monkeypatch.setattr(annotate, "_placer", lambda *a: lambda x, y, t, font, underline=0.0: put.append((t, x, y)))
    v = SimpleNamespace(view_basis=((1, 0, 0), (0, 1, 0), (0, 0, 1)), hidden_elements=frozenset(), view_origin=(0, 0, 0),
                        crop=(-10, -10, 10, 10), view_id=7, offset=(0.1, 0.4), scale=1.0)
    note = TextNote(1, 7, (0.0, 0.0, 0.0), text, size, width_pt / 864, family=family, lines=lines, tab=tab, flags=flags)
    page = pdf.new_document().new_page(width=600, height=500)
    assert annotate.draw_notes(page, v, [note]) == 1
    x0, y0 = 0.1 * 864, 500 - 0.4 * 864
    return [(t, x - x0, y - y0) for t, x, y in put]


def test_a_line_broken_inside_a_list_item_starts_at_its_indent():
    rtf = "{\\rtf1\\deftab369{\\fonttbl{\\f0 Verdana;}}\\pard{\\pntext\\f0 1.\\tab}\\fi-369\\li369 FITTED:\\line -\\tab ON MAINS\\par}"
    lines = [ln for ln in rtf_lines(rtf)[0] if ln[0].strip()]
    assert [(ln[3], ln[4]) for ln in lines] == [(369, -369), (369, 0)]


def test_a_tab_past_the_indent_goes_to_the_next_stop_and_later_lines_to_the_indent(monkeypatch):
    text = "-\tON CONNECTION TO ALL EQUIPMENT"
    got = _print(monkeypatch, text, [(text, False, False, 400, 0)], 150, tab=400)
    assert got[0][:2] == ("-", pytest.approx(20))
    assert got[1][1] == pytest.approx(39.75) and got[2][1] == pytest.approx(20)  # stops of 106 whole pixels, not 106.7


def test_a_number_wider_than_its_hanging_indent_pushes_its_text(monkeypatch):
    font = ("Arial", False, False)
    short = _print(monkeypatch, "9.\tPIPES", [("9.\tPIPES", False, False, 300, -300)], 300)
    wide = _print(monkeypatch, "100.\tPIPES", [("100.\tPIPES", False, False, 300, -300)], 300)
    assert short[1][1] == pytest.approx(15)
    assert wide[1][1] == pytest.approx(true_len("100. ", font, 10), abs=0.01)


@pytest.mark.usefixtures("not_installed")
@pytest.mark.parametrize("family, over, printed", [
    ("Arial Narrow", 0.5, 1), ("Arial Narrow", 0.6, 2), ("Arial", 1.3, 1), ("Arial", 1.5, 2)])
def test_a_line_runs_over_its_box_as_far_as_its_font_allows(monkeypatch, family, over, printed):
    width = true_len("ELECTRICAL ROOM", (family, False, False), 10) - over
    assert len(_print(monkeypatch, "ELECTRICAL ROOM", [("ELECTRICAL ROOM", False, False, 0)], width, family)) == printed


def test_spaces_at_a_lines_end_hang_past_the_box(monkeypatch):
    width = true_len("LUMINAIRES TO SERVE", ("Arial", False, False), 10) + 0.1
    assert len(_print(monkeypatch, "LUMINAIRES TO SERVE  ", [("LUMINAIRES TO SERVE  ", False, False, 0)], width)) == 1


@pytest.mark.usefixtures("not_installed")
def test_a_bold_number_does_not_lend_its_text_its_allowance(monkeypatch):
    font = ("Arial Narrow", False, False)
    line = ("1.\tELECTRICAL ROOM", True, False, 300, -300, [("1.\t", True, False), ("ELECTRICAL ROOM", False, False)])
    got = _print(monkeypatch, line[0], [line], 15 + true_len("ELECTRICAL ROOM", font, 10) - 0.8, "Arial Narrow")
    assert len(got) == 3  # the number and two lines


@pytest.mark.usefixtures("not_installed")
def test_a_verdana_note_stands_at_revits_height(monkeypatch):
    (_t, _x, y), = _print(monkeypatch, "NOTES", [("NOTES", False, False, 0)], 200, "Verdana", 27.5)
    assert y == pytest.approx(0.997 * 27.5)


def test_a_notes_flags_align_it():
    assert [alignment(flags) for flags in (0x2440, 0x2481, 0x2302)] == ["left", "centre", "right"]


@pytest.mark.usefixtures("not_installed")
def test_a_note_hung_by_its_middle_counts_its_empty_last_line(monkeypatch):
    # "Legend component" and an empty line, centred in its row: Revit prints it half a line higher
    line, empty = ("KEY", False, False, 0), ("", False, False, 0)
    (_t, _x, one), = _print(monkeypatch, "KEY", [line], 200, flags=0x440)
    (_t, _x, two), = _print(monkeypatch, "KEY", [line, empty], 200, flags=0x440)
    assert one - two == pytest.approx(annotate.LINE_PITCH * 10 / 2)


def test_a_word_wider_than_its_box_starts_at_its_left(monkeypatch):
    (_t, x, _y), = _print(monkeypatch, "M", [("M", False, False, 0)], 1, flags=0x281)
    assert x == pytest.approx(-0.5)


def test_a_line_that_begins_with_a_tab_starts_at_the_first_stop(monkeypatch):
    got = _print(monkeypatch, "\t- PUMPS", [("\t- PUMPS", False, False, 0, 0)], 300, tab=283)
    assert [(t, pytest.approx(x)) for t, x, _y in got if t] == [("- PUMPS", 75 * 72 / 384)]  # 75.5 pixels


def test_a_line_breaks_after_a_hyphen_only_before_a_letter():
    from rvt_prt.render import text
    font = ("Arial Narrow", False, False)
    wide = lambda t: text.true_len(t, font, 10.0) + 0.1
    assert text.wrap("refer to E-00-680-xx-010", wide("refer to E-00-680-"), 10.0, font) == ["refer to E-00-680-", "xx-010"]
    assert text.wrap("refer to E-00-680-010", wide("refer to E-00-680-"), 10.0, font) == ["refer to", "E-00-680-010"]
    assert text.wrap("on - off", wide("on - off"), 10.0, font) == ["on - off"]
    pieces = [("refer to ", font), ("NON-COMBUSTIBLE", ("Arial Narrow", True, False))]
    got = text.wrap_runs(pieces, wide("refer to ") + 30.0, 10.0)
    assert ["".join(t for t, _f in ln) for ln in got] == ["refer to NON-", "COMBUSTIBLE"]
