"""The colours a view's filters give the elements they match (filters.Look), in a plan's lines."""
from types import SimpleNamespace

import numpy as np
import pytest

from rvt_prt.geometry import linkgeom
from rvt_prt.model import filters
from rvt_prt.render import layers, linework

TRAY = -2008130
ORANGE, BLUE = (1.0, 0.5, 0.25), (0.0, 0.5, 1.0)
NAMED = lambda name: filters.Filter(1, name, frozenset({TRAY}), tree=("rule", filters.TYPE_NAME, "FilterStringEquals", name))
EVERY = filters.Filter(2, "every tray", frozenset({TRAY}))


def settings(**objects):
    """The graph of an OverrideGraphicSettings with these overrides {field: its object's fields}."""
    made = [SimpleNamespace(name="OverrideGraphicSettings", fields={"m_bHalftone": False, **{k: i for i, k in enumerate(objects, 1)}})]
    made += [SimpleNamespace(name="", fields=f) for f in objects.values()]
    return SimpleNamespace(objects=made, target=lambda i, p: p)


def pattern(i):
    return {"m_fillPatternId": {"m_id": {"m_id64": i}}}


def test_a_solid_background_gives_the_fill_and_a_hatched_foreground_does_not():
    g = settings(m_oProjFillPattern=pattern(73), m_oProjFillColor={"m_color": 0}, m_oProjPenColor={"m_color": filters.NO_COLOUR},
                 m_oSurfaceBackgroundPatternIdOverrider=pattern(68), m_oSurfaceBackgroundPatternColorOverrider={"m_color": 0x4080FF})
    look = filters._look(g, 0, {68})
    assert [round(c * 255) for c in look.fill] == [0xFF, 0x80, 0x40] and look.line is None


def test_a_transparency_is_read_and_none_is_no_override():
    clear = lambda percent: filters._look(settings(m_oSurfacesTransparency={"m_transparency": percent}), 0, set())
    assert clear(40) == filters.Look(clear=0.4) and clear(0) == filters.Look()


def test_the_first_filter_that_sets_a_part_has_it():
    looks = [(NAMED("LADDER"), filters.Look(fill=ORANGE)), (EVERY, filters.Look(line=BLUE, fill=BLUE))]
    values = lambda name: {filters.TYPE_NAME: name}
    assert filters.look(looks, TRAY, None, values("LADDER")) == filters.Look(BLUE, ORANGE)
    assert filters.look(looks, TRAY, None, values("BASKET")) == filters.Look(BLUE, BLUE)
    assert filters.look(looks, -1, None, values("LADDER")) is None


def box(tag, x, z):
    verts = np.array([(x, 0, z), (x + 4, 0, z), (x + 4, 1, z), (x, 1, z)], float)
    return linkgeom.Item("", verts, np.array([(0, 1, 2), (0, 2, 3)]), "", TRAY, np.eye(4), "", tag)


def drawn(items, changed, up=False):
    segs = linkgeom.plan_lines(items, 0.0, 10.0, record=True)[1]
    return linework._relooked([(segs, 0.5, (0.0, 0.0, 0.0), None, "")], changed, items, up)


def test_a_fill_goes_under_its_own_lines_and_over_what_is_lower():
    items = [box(7, 0, 5.0), box(8, 2, 1.0)]  # the one listed first is on top
    lines, fills = drawn(items, {7: filters.Look(line=BLUE, fill=ORANGE)})
    tags = [segs.table[segs.codes[0]][0] for segs, *_rest in lines]
    assert tags == [8, 7] and [layer[2] for layer in lines] == [(0.0, 0.0, 0.0), BLUE]
    ((area, rgb, pattern),), = fills.values()
    assert list(fills) == [id(lines[1][0])] and area.area == pytest.approx(4.0) and rgb == ORANGE and pattern is None
    assert [segs.table[segs.codes[0]][0] for segs, *_rest in drawn(items, {7: filters.Look(fill=ORANGE)}, up=True)[0]] == [7, 8]


def test_inner_lines_do_not_split_the_fill_and_open_ones_enclose_nothing():
    square = [((0, 0), (2, 0)), ((2, 0), (2, 2)), ((2, 2), (0, 2)), ((0, 2), (0, 0))]
    assert linework._enclosed(np.array([*square, ((1, 0), (1, 2))], float)).area == pytest.approx(4.0)
    assert linework._enclosed(np.array(square[:3], float)).is_empty


def test_fills_keep_their_place_between_the_strokes():
    stroke = lambda c: (np.array([[0.0, 1.0]]), np.array([[0.0, 1.0]]), (c, c, c), 1.0, 1, None)
    text = layers._operators([stroke(0.25), "FILL\n", stroke(0.75)])
    assert text.index("0.25 0.25") < text.index("FILL") < text.index("0.75 0.75")


def test_a_fill_outside_the_crop_draws_nothing_and_a_hole_stays_open():
    import shapely
    assert linework._fill_ops(shapely.Polygon(), ORANGE) == "" == linework._fill_ops(shapely.LineString([(0, 0), (1, 1)]), ORANGE)
    text = linework._fill_ops(shapely.box(0, 0, 9, 9).difference(shapely.box(2, 2, 3, 3)), ORANGE)
    assert text.count(" m\n") == 2 and text.endswith("h\nf* Q\n")
