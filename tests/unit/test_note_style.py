"""Text notes that are turned, or styled by their text type (annotations, render.annotate)."""
import math
from types import SimpleNamespace

import pytest

from rvt_prt import pdf
from rvt_prt.elements import annotations, titleblock
from rvt_prt.render import annotate, text


def test_a_line_is_underlined_where_all_its_words_are():
    rtf = r"{\rtf1\pard\ul\b HEADING ONE\ulnone\b0\par plain\par \ul part\ul0  of it\par}"
    assert [(line[0], line[1], line[6]) for line in titleblock.rtf_lines(rtf)[0]] == [
        ("HEADING ONE", True, True), ("plain", False, False), ("part of it", False, False)]


def test_a_text_types_style_adds_to_the_notes_own():
    plain = ("a b", False, False, 0, 0, None, False)
    mixed = ("a b", False, False, 0, 0, [("a ", False, False), ("b", True, False)], True)
    assert annotations._styled(plain, True, False, True) == ("a b", True, False, 0, 0, None, True)
    assert annotations._styled(mixed, False, True, False)[5] == [("a ", False, True), ("b", True, True)]
    assert annotations._styled(mixed, True, False, False)[5] is None  # all bold: no longer mixed


def view(basis=((1, 0, 0), (0, 1, 0), (0, 0, -1))):
    return SimpleNamespace(view_id=9, view_basis=basis, view_origin=(0, 0, 0), crop=(-9, -9, 9, 9), scale=1 / 12, offset=(0.1, 0.1),
                           hidden_elements=frozenset())


@pytest.mark.parametrize("base, basis, degrees", [
    ((1, 0, 0), ((1, 0, 0), (0, 1, 0), (0, 0, -1)), 0),
    ((0, 1, 0), ((1, 0, 0), (0, 1, 0), (0, 0, -1)), 90),
    ((0, 1, 0), ((0, 1, 0), (-1, 0, 0), (0, 0, -1)), 0),  # a view turned with its note: level on the sheet
])
def test_a_note_is_turned_about_its_origin_as_it_reads_in_the_view(monkeypatch, base, basis, degrees):
    drawn, lines = [], []
    monkeypatch.setattr(annotate, "put_text", lambda page, at, t, **kw: drawn.append((at, t, kw.get("morph"))))
    monkeypatch.setattr(text.pdf, "polyline_ops", lambda page, parts, colour, width: lines.append((parts[0], width)) or "")
    page = pdf.new_document().new_page(width=200, height=200)
    note = annotations.TextNote(1, 9, (0.0, 0.0, 0.0), "Ab", 10.0, 0.1, lines=[("Ab", False, False, 0, 0, None, True)], base=base)
    annotate.draw_notes(page, view(basis), [note])
    (at, _text, morph), ((start, end), width) = drawn[0], lines[0]
    ox, oy = 0.1 * 864, 200 - 0.1 * 864
    along = (math.cos(math.radians(degrees)), -math.sin(math.radians(degrees)))
    down = (-along[1], along[0])
    assert (at[0] - ox) * along[0] + (at[1] - oy) * along[1] == pytest.approx(0, abs=1e-6)  # hung from its top left
    assert (at[0] - ox) * down[0] + (at[1] - oy) * down[1] > 5
    assert (morph is None) == (degrees == 0)
    length = text.text_len("Ab", ("Arial", False, False), 10.0)
    assert end[0] - start[0] == pytest.approx(along[0] * length) and end[1] - start[1] == pytest.approx(along[1] * length)
    assert width == pytest.approx(0.66)
