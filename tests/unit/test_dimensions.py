"""Dimensions: Revit's feet and inches, which are printed, and where their lines and text go."""
from types import SimpleNamespace

import numpy as np
import pytest

from rvt_prt import pdf
from rvt_prt.elements import dimensions as D
from rvt_prt.model import units
from rvt_prt.render import annotate, state


@pytest.mark.parametrize("feet, no_zero, tight, text", [
    (5 + 6.5 / 12, False, False, "5' - 6 1/2\""),
    (5 + 6.5 / 12, True, True, "5'-6 1/2\""),
    (7 + 0.625 / 12, True, True, "7'-0 5/8\""),  # the inches' 0 stays after feet
    (0.5, False, False, "0' - 6\""),
    (0.5, True, False, "6\""),
    (0.5 / 12, True, False, "1/2\""),
    (1 - 1e-6, False, False, "1' - 0\""),  # rounds up to the foot
    (-1.5, False, False, "-1' - 6\""),
])
def test_feet_and_inches(feet, no_zero, tight, text):
    assert units.feet_inches(feet, 1 / 192, no_zero, tight) == text


def test_a_sketchs_dimensions_are_not_printed():
    assert D.measures_sketch([1, 2], {1, 2, 3})
    assert not D.measures_sketch([1, 9], {1, 2, 3})
    assert not D.measures_sketch([], {1})


def view(hidden=()):
    axes = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
    return SimpleNamespace(view_id=7, view_basis=axes, view_origin=(0.0, 0.0, 0.0), crop=(-9.0, -9.0, 9.0, 9.0), scale=0.1,
                           offset=(0.5, 0.5), hidden_elements=frozenset(hidden))


def linear(**style):
    s = D.Style(witness_extension=0.01, line_extension=0.02, text_offset=0.005, **style)
    ends = (0.0, 0.0, 0.0), (0.0, 2.0, 0.0)  # up the page
    wit = [D.Witness(p, (-1.0, p[1], 0.0), 0.03, fixed, False) for p, fixed in zip(ends, (True, False))]
    return D.Dimension(1, 7, s, ends, False, wit, [D.Text((0.0, 1.0, 0.0), (0.0, 0.0), "24")])


def drawn(d, v=None):
    page = pdf.new_document().new_page(width=864, height=864)
    n = annotate.draw_dimensions(page, v or view(), [d])
    segs = [sorted([(round(p.x / 864, 4), round(1 - p.y / 864, 4)) for p in i[1:3]])
            for g in page.get_drawings() for i in g["items"] if i[0] == "l"]
    return n, segs, page


def test_a_linear_dimensions_lines():
    n, segs, page = drawn(linear())
    assert n == 1
    assert [(0.5, 0.48), (0.5, 0.72)] in segs  # past both witnesses
    assert [(0.47, 0.5), (0.5, 0.5)] in segs  # a fixed length towards the element
    assert [(0.43, 0.7), (0.5, 0.7)] in segs  # to its gap from the element
    assert [(0.5, 0.5), (0.51, 0.5)] in segs and [(0.5, 0.7), (0.51, 0.7)] in segs  # past the line
    line = page.get_text("dict")["blocks"][0]["lines"][0]
    assert np.allclose(line["dir"], (0, -1), atol=1e-3)  # reads from the right
    x0, y0, x1, y1 = line["bbox"]
    assert x1 < 0.5 * 864 + 1 and abs((y0 + y1) / 2 - 0.4 * 864) < 1  # left of the line, half way


def test_ticks_lean_with_the_line_and_arrows_point_out():
    _n, segs, _p = drawn(linear(tick_type=D.DIAGONAL, tick_size=0.004))
    assert [(0.498, 0.502), (0.502, 0.498)] in segs
    _n, _segs, page = drawn(linear(tick_type=D.ARROW, tick_size=0.01, tick_angle=0.35, tick_filled=True))
    arrows = [g["rect"] for g in page.get_drawings() if g.get("fill")]
    assert sorted((round(1 - r.y1 / 864, 3), round(1 - r.y0 / 864, 3)) for r in arrows) == [(0.5, 0.51), (0.69, 0.7)]


def test_a_radius_crosses_its_centre():
    d = D.Dimension(1, 7, D.Style(centre_mark=0.004), ((0.0, 0.0, 0.0), (2.0, 0.0, 0.0)), True)
    _n, segs, _p = drawn(d)
    assert sorted(segs) == [[(0.498, 0.498), (0.502, 0.502)], [(0.498, 0.502), (0.502, 0.498)], [(0.5, 0.5), (0.7, 0.5)]]


def test_hidden_dimensions_are_left_out():
    assert drawn(linear(), view(hidden={1}))[0] == 0
    state.HIDDEN[7] = frozenset({annotate.DIMENSION_CATEGORY})
    try:
        assert drawn(linear())[0] == 0
    finally:
        state.HIDDEN.clear()

