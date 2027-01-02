"""Annotation and detail symbols in the look a view's filters give them (annotate.draw_details)."""
from types import SimpleNamespace

import numpy as np
import pytest

from rvt_prt import pdf
from rvt_prt.elements import families
from rvt_prt.model import filters, pens
from rvt_prt.render import annotate, state

DETAIL, TYPE = -2002000, filters.TYPE_NAME


def named(name):
    rule = (TYPE, "FilterStringEquals", name)
    return filters.Filter(1, name, frozenset({DETAIL}), (rule,), ("rule", *rule))


@pytest.fixture
def drawn(monkeypatch):
    """What draw_details strokes of two pipes, types SWP and VP, by the filters given."""
    out = []
    monkeypatch.setattr(annotate, "_draw_family", lambda page, place, curves, texts, pale=False, look=None: out.append((curves[0], look, pale)) or 1)
    monkeypatch.setattr(state, "SYMBOL_VALUES", {5: {TYPE: "SWP"}, 6: {TYPE: "VP"}})

    def draw(looks=(), hidden=()):
        out.clear()
        monkeypatch.setattr(state, "FILTER_LOOKS", {9: list(looks)})
        monkeypatch.setattr(state, "HIDDEN_FILTERS", {9: list(hidden)})
        v = SimpleNamespace(view_id=9, view_basis=((1, 0, 0), (0, 1, 0), (0, 0, 1)), view_origin=(0, 0, 0), crop=(-9, -9, 9, 9), scale=1.0, offset=(0, 0),
                            hidden_elements=frozenset(), draw_order=None)
        sheet = SimpleNamespace(viewports=[v], view_id=None)
        items = [(9, np.eye(4), [name], [], DETAIL, i) for i, name in ((5, "SWP"), (6, "VP"))]
        annotate.draw_details(pdf.new_document().new_page(width=99, height=99), sheet, [], [], items)
        return list(out)
    return draw


def test_a_symbol_takes_the_look_of_the_filter_it_matches(drawn):
    look = filters.Look(line=(1.0, 0.8, 0.5), pen=5)
    assert drawn([(named("SWP"), look)]) == [("SWP", look, False), ("VP", None, False)]


def test_a_symbol_a_filter_hides_is_left_out(drawn):
    assert [name for name, *_r in drawn(hidden=[named("VP")])] == ["SWP"]


def test_a_filters_pen_and_colour_stand_for_the_line_styles(monkeypatch):
    got = []
    monkeypatch.setattr(state, "PEN_PATH", "model.rvt")
    for name in ("style_pens", "style_colours", "style_dashes"):
        monkeypatch.setattr(pens, name, lambda path: {})
    monkeypatch.setattr(pens, "line_patterns", lambda path: {3: (4.0, 2.0)})
    monkeypatch.setattr(pens, "annotation_width_pt", lambda path, pen: 0.4 * pen)
    monkeypatch.setattr(annotate, "stroke_segments", lambda page, x, y, colour, width, *a, **k: got.append((colour, width, k.get("dashes") or a)))
    page = pdf.new_document().new_page(width=99, height=99)
    annotate._draw_family(page, lambda p: p, [families.Styled([(0, 0, 0), (1, 0, 0)])], [], look=filters.Look(line=(1.0, 0.8, 0.5), pen=5, pattern=3))
    (colour, width, dashes), = got
    assert colour == (1.0, 0.8, 0.5) and width == pytest.approx(2.0) and "4.0" in str(dashes)


def test_a_filters_solid_fill_paints_a_symbols_mask(monkeypatch):
    got = []
    monkeypatch.setattr(pdf, "polyline_ops", lambda page, rings, colour, **k: got.append(k["fill"]) or "")
    monkeypatch.setattr(pdf, "stroke_raw", lambda page, ops: None)
    page = pdf.new_document().new_page(width=99, height=99)
    mask = families.Styled([(0, 0, 0), (1, 0, 0), (1, 1, 0)])
    mask.fill, mask.rings = (1.0, 1.0, 1.0), [list(mask)]
    annotate._draw_family(page, lambda p: p[:2], [mask], [], look=filters.Look(fill=(1.0, 0.0, 0.0)))
    annotate._draw_family(page, lambda p: p[:2], [mask], [], look=filters.Look(line=(1.0, 0.0, 0.0)))
    assert got == [(1.0, 0.0, 0.0), (1.0, 1.0, 1.0)]
