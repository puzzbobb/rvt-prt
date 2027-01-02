"""Imported CAD files (geometry.imports) and drawing them (render.cad)."""
import math
from types import SimpleNamespace

import numpy as np
import pytest

from rvt_prt import pdf
from rvt_prt.elements import savedgraphics
from rvt_prt.geometry import imports
from rvt_prt.model import fonts, gdi
from rvt_prt.render import cad, state
from rvt_prt.render.primitives import PT

STYLE = 7


def _import(points=(), counts=(), low=10.0, high=10.0, view=None, texts=(), fills=()):
    return imports.Import(1, 50, view, low, high, np.array(points, float).reshape(-1, 2), np.array(counts, np.int64),
                          np.full(len(counts), STYLE), list(fills), list(texts))


def _view(**kw):
    kw = {"view_id": 9, "view_range": (10.0, 1.0, 14.0, 10.0, 20.0), "drafting": False, "worksets": None, "hidden_elements": frozenset(), "halftones": frozenset(),
          "view_basis": ((1, 0, 0), (0, 1, 0), (0, 0, 1)), "view_origin": (0, 0, 0), "crop": (-50, -50, 50, 50), "scale": 0.01,
          "offset": (0.1, 0.1), **kw}
    return SimpleNamespace(**kw)


def test_a_spline_passes_through_its_ends_and_follows_its_curve():
    arc = {"m_Degree": 2, "m_Knots": [0, 0, 0, 1, 1, 1],  # a quarter circle, exactly: a rational one
           "m_ctrlPoints": [{"m_Point": [1, 0, 0], "m_w": 1.0}, {"m_Point": [1, 1, 0], "m_w": math.sqrt(0.5)}, {"m_Point": [0, 1, 0], "m_w": 1.0}]}
    pts = savedgraphics.spline_points(arc)
    np.testing.assert_allclose(pts[[0, -1]], [[1, 0, 0], [0, 1, 0]], atol=1e-12)
    np.testing.assert_allclose(np.hypot(pts[:, 0], pts[:, 1]), 1.0)
    assert savedgraphics.spline_points({**arc, "m_Knots": [0, 1]}) is None


def test_a_block_is_drawn_where_each_level_places_it():
    block, drawing, out = imports._Parts(), imports._Parts(), imports._Parts()
    block.points, block.counts, block.styles = [np.array([[0, 0, 0], [1.0, 0, 0]])], [np.array([2])], [np.array([STYLE])]
    block.texts = [imports.Text(("A",), (1.0, 0, 0), (1.0, 0, 0), 8, 1.0, 0.2, 0.5, 1.0, ("Arial", False, False), STYLE)]
    quarter = np.array([[0, -2.0, 0, 5], [2.0, 0, 0, 0], [0, 0, 2.0, 0], [0, 0, 0, 1]])  # twice the size, turned, moved
    drawing.blocks = [(2, quarter)]
    imports._place(None, {1: drawing, 2: block}, {}, 1, np.diag([10.0, 10, 10, 1]), out, 0)
    np.testing.assert_allclose(out.points[0], [[50, 0], [50, 20]], atol=1e-9)
    text, = out.texts
    np.testing.assert_allclose([*text.point, *text.base, text.height, text.width], [50, 20, 0, 1, 20, 10], atol=1e-9)


@pytest.mark.parametrize("low, high, seen", [
    (10.0, 10.0, True),  # flat on the view's bottom
    (20.0, 20.0, False),  # flat on its top: the next storey's
    (3.0, 10.0, False),  # up to its bottom from below
    (3.0, 12.0, True),
    (25.0, 26.0, False),
])
def test_a_plan_shows_the_models_cad_files_in_its_range(monkeypatch, low, high, seen):
    monkeypatch.setattr(state, "HIDDEN", {})
    assert bool(cad.shown(_view(), [_import(low=low, high=high)])) == seen


def test_a_view_shows_its_own_cad_files_and_not_what_it_hides(monkeypatch):
    monkeypatch.setattr(state, "HIDDEN", {})
    own, model = _import(view=9), _import()
    legend = _view(view_range=None, drafting=True)
    assert cad.shown(legend, [own, model, _import(view=8)]) == [own]
    assert not cad.shown(_view(hidden_elements=frozenset({1})), [own, model])
    monkeypatch.setattr(state, "HIDDEN", {9: frozenset({50})})
    assert not cad.shown(_view(), [own, model])


def test_lines_are_thinned_to_what_the_scale_shows_and_kept_apart():
    t = np.linspace(0, 2 * np.pi, 65)
    circle = np.column_stack([np.cos(t), np.sin(t)])
    points = np.vstack([circle, [[5, 5], [6, 5]], [[90, 90], [95, 90]]])  # the last outside the crop
    segs, styles = cad._segments(_import(points, [65, 2, 2]), np.zeros(2), np.eye(2), (-50, -50, 50, 50), 0.01)
    assert len(segs) == len(styles) < 40  # of 65
    np.testing.assert_allclose(segs[-1], [[5, 5], [6, 5]])
    np.testing.assert_allclose(segs[1:-1, 0], segs[:-2, 1])  # the circle one line
    middle = segs[:-1].mean(axis=1)
    assert np.hypot(middle[:, 0], middle[:, 1]).min() > 0.985


@pytest.mark.parametrize("align, left, baseline", [
    (0, 0.0, 0.8),  # left, top
    (8, 0.0, -0.2),  # left, bottom
    (126, -1.5, 0.3),  # centre, middle
    (138, -3.0, -0.2),  # right, bottom
])
def test_a_text_hangs_from_its_point_by_its_alignment(monkeypatch, align, left, baseline):
    put = []
    monkeypatch.setattr(cad, "put_text", lambda page, at, text, **kw: put.append((at, kw)))
    page = pdf.new_document().new_page(width=500, height=500)
    t = imports.Text(("Room",), (0.0, 0.0), (1.0, 0.0), align, 1.0, 0.2, 3.0, 1.0, ("Arial", False, False), STYLE)
    cad._text(page, _view(), t, np.array([0.0, 0.0]), np.array([1.0, 0.0]), (0, 0, 0))
    (at, kw), = put
    k = 0.01 * 864
    assert at.x == pytest.approx(86.4 + left * k) and at.y == pytest.approx(500 - 86.4 + baseline * k)
    assert cad.text_len("Room", t.font, kw["fontsize"]) * kw["morph"][1].a == pytest.approx(3.0 * k)  # as wide as Revit's


@pytest.mark.parametrize("x, shown", [(4.0, "27.24"), (-0.6, ".24"), (9.6, "27"), (-3.0, None), (12.0, None)])
def test_the_crop_cuts_a_text_letter_by_letter(monkeypatch, x, shown):
    put, raw = [], []
    monkeypatch.setattr(cad, "put_text", lambda page, at, text, **kw: put.append(text))
    monkeypatch.setattr(cad, "text_len", lambda s, font, size: 0.25 * len(s) * PT)  # letters 0.25 wide
    monkeypatch.setattr(cad.pdf, "stroke_raw", lambda page, ops: raw.append(ops))
    page = SimpleNamespace(rect=SimpleNamespace(height=10 * PT))
    view = SimpleNamespace(crop=(0.0, 0.0, 10.0, 10.0), scale=1.0, offset=(0.0, 0.0))
    t = imports.Text(("27.24",), (0.0, 0.0), (1.0, 0.0), 8, 0.4, 0.1, 1.25, 0.4, ("Arial", False, False), STYLE)
    assert cad._text(page, view, t, np.array([x, 5.0]), np.array([1.0, 0.0]), (0, 0, 0)) == (shown is not None)
    assert put == ([shown] if shown else [])
    assert [op[0] for op in raw] == (["q", "Q"] if shown in (".24", "27") else [])  # a letter the edge crosses is clipped


def test_a_fill_is_clipped_to_the_crop_and_keeps_its_hole():
    page = pdf.new_document().new_page(width=1000, height=1000)
    square = lambda r: np.array([[-r, -r], [r, -r], [r, r], [-r, r], [-r, -r]], float)
    assert cad._fills(page, _view(offset=(0.5, 0.5)), [([square(80), square(20)], (1, 0, 0)), ([square(1) + 200], (0, 1, 0))]) == 1
    (drawn,) = pdf.page_drawings(page)
    assert drawn["fill"] == (1, 0, 0) and drawn["rect"].width == pytest.approx(864, abs=0.1)
    grey = pdf.rasterise(page, 36, gray=True)
    centre = np.asarray(grey)[grey.shape[0] // 2 - 34, 216]
    assert centre > 250  # the hole


@pytest.mark.skipif(fonts._find("Arial", False, False)[1] != "Arial", reason="needs Arial")
@pytest.mark.parametrize("width, wide", [(0.985, 1.0), (0.83, 0.83)])
def test_a_text_hangs_by_its_lines_and_their_leading(width, wide):
    # as an MEP model's survey levels: lines of 100 pixels, 19 of them descent, and 3 of leading, of 89 pixel Arial
    gdi.em_of_height.cache_clear()
    font, high = ("Arial", False, False), 100 / 89 * 20 / 864
    natural = fonts.text_length("Level", font, 20.0) / 864
    t = imports.Text(("Level", "Level"), (0.0, 0.0), (1.0, 0.0), 8, high, 0.19 * high, natural * width, 2.06 * high, font, STYLE)
    doc = pdf.new_document()
    page = doc.new_page(width=900, height=900)
    cad._text(page, _view(scale=1.0), t, np.array([0.5, 0.5]), np.array([1.0, 0.0]), (0, 0, 0))
    spans = [s for b in pdf.open_document(pdf.finished_bytes(doc, []))[0].get_text("dict")["blocks"] for ln in b["lines"] for s in ln["spans"]]
    first, last = sorted(s["origin"][1] for s in spans)
    assert last - first == pytest.approx(1.03 * high * 864, abs=0.02)
    assert spans[0]["size"] == pytest.approx(20.0 * wide ** 0.5, abs=0.05)  # the reader's size: of a squeezed letter, its mean
