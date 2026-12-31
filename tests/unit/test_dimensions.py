"""Dimensions: Revit's feet and inches, which are printed, and where their lines and text go."""
import math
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


def test_degrees():
    fmt = ("degrees", "degree", 0.01)
    assert units.format_number(math.radians(82.5), fmt) == "82.50\u00b0"
    assert units.format_number(math.radians(82.5), fmt, no_trailing=True) == "82.5\u00b0"
    assert units.format_number(math.radians(90), fmt, no_trailing=True) == "90\u00b0"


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


def test_a_line_barely_past_upright_still_reads_up():
    d = linear()
    d.ends = d.ends[0], (0.001, 2.0, 0.0)
    lean = [drawn(d)[2]]
    d.ends = d.ends[::-1]  # drawn downwards
    lean.append(drawn(d)[2])
    d.ends = (0.0, 0.0, 0.0), (-0.001, 2.0, 0.0)
    lean.append(drawn(d)[2])
    for page in lean:
        line = page.get_text("dict")["blocks"][0]["lines"][0]
        assert line["dir"][1] < -0.99 and line["bbox"][2] < 0.5 * 864 + 1


def angle(value, origin):
    """An angular dimension of the x and y axes, 2 ft from their crossing."""
    f = {"m_witnessRefs": [{"m_gapToElt": 0.03, "m_oldRefSegEnds": [(1.0, 0.0, 0.0), (1.5, 0.0, 0.0)]},
                           {"m_gapToElt": 0.03, "m_oldRefSegEnds": [(0.0, 1.0, 0.0), (0.0, 3.0, 0.0)]}],
         "m_refPnts": [(2.0, 0.0, 0.0), (0.0, 2.0, 0.0)], "m_ArrSegInfo": [{"m_lockedValue": value}], "m_origin": origin}
    arc = {"m_center": (0.0, 0.0, 0.0), "m_xVec": (1.0, 0.0, 0.0), "m_yVec": (0.0, 1.0, 0.0), "m_radius": 2.0}
    d = D.Dimension(1, 7, D.Style(), ())
    return d if D._angle(d, f, arc) else None


def test_an_angle_is_measured_on_the_side_of_its_origin():
    near, far = angle(math.pi / 2, (1.0, 1.0, 0.0)), angle(3 * math.pi / 2, (-1.0, -1.0, 0.0))
    assert np.allclose(near.arc[len(near.arc) // 2][:2], (2 ** 0.5, 2 ** 0.5), atol=0.06)
    assert np.allclose(far.arc[len(far.arc) // 2][:2], (-(2 ** 0.5), -(2 ** 0.5)), atol=0.06)
    assert angle(1.0, (1.0, 1.0, 0.0)) is None  # its points are out of date
    assert [w.crosses for w in near.witnesses] == [False, True]
    near.texts = [D.Text((2 ** 0.5, 2 ** 0.5, 0.0), (0.0, 0.0), "90")]
    n, segs, _page = drawn(near)
    assert n == 1 and [(0.68, 0.5), (0.7, 0.5)] in segs  # the witness line to the element that ends at 1.5 ft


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

