"""The solid colours of a view in the Consistent Colors style (surfaces.py, linework._relooked)."""
from types import SimpleNamespace

import numpy as np
import pytest
from shapely.geometry import box

from rvt_prt.elements.patterns import Grid
from rvt_prt.geometry import surfaces
from rvt_prt.render import linework

RED, BLUE, GREEN, GREY = (1.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0), surfaces.DEFAULT


def slab(x0, y0, x1, y1, z):
    return np.array([[(x0, y0, z), (x1, y0, z), (x1, y1, z)], [(x0, y0, z), (x1, y1, z), (x0, y1, z)]], float)


CROSS = Grid(0.0, (0.0, 0.0), 0.0, 0.25, ())


def colour(p, *args):
    return p.surface(*args)[0]


def paint(**kw):
    p = object.__new__(surfaces.Paint)
    p.symbols, p.systems, p.faces, p._kept = SimpleNamespace(saved=None), {7: 70}, {}, {}
    p.colours = {1: (RED, 0.0), 2: (BLUE, 0.0), 3: (GREEN, 0.4), 4: (GREEN, 1.0)}
    p.by_system, p.by_category = {70: 2}, {-5: 3}
    p.patterns = {4: (GREY, [CROSS])}
    p.__dict__.update(kw)
    return p


def test_a_system_types_material_goes_over_the_familys_then_the_categorys_then_grey():
    p = paint()
    assert colour(p, 1, 7, -5) == BLUE and colour(p, 1, 8, -5) == RED
    assert colour(p, None, 8, -5) == pytest.approx((0.4, 1.0, 0.4)) and colour(p, None, 8, -6) == GREY


def test_a_transparent_surface_fills_nothing_and_a_filters_transparency_goes_over_the_materials():
    p = paint()
    assert colour(p, 4, 8, -6) is None and colour(p, 1, 8, -6, 1.0) is None
    assert colour(p, 1, 8, -6, 0.4) == pytest.approx((1.0, 0.4, 0.4)) and colour(p, None, 8, -6, 1.0) is None


def test_the_highest_surface_is_painted_last_and_an_upright_one_not_at_all():
    frame = np.concatenate([slab(0, 0, 4, 4, 0.0), slab(0, 0, 1, 4, 2.0)])  # its back and its rim
    side = np.array([[(0, 0, 0), (4, 0, 0), (4, 0, 9)]], float)
    got = surfaces.areas([("frame", frame), ("glass", slab(0, 0, 4, 4, 1.0)), ("side", side)])
    assert [(round(a.area, 3), m) for a, m in got] == [(16.0, "frame"), (16.0, "glass"), (4.0, "frame")]


def test_what_is_wholly_above_the_cut_is_left_out_unless_its_category_shows_there():
    tris = np.concatenate([slab(0, 0, 1, 1, 3.0), slab(0, 0, 1, 1, 9.0)])
    assert len(surfaces._below(tris, 5.0, None)) == 2 and len(surfaces._below(tris, 5.0, 10.0)) == 4


def item(tag, category):
    return SimpleNamespace(tag=tag, category=category, verts=slab(0, 0, 2, 2, 1.0).reshape(-1, 3), faces=np.arange(6).reshape(-1, 3))


def test_a_services_background_prints_no_fill():
    v = SimpleNamespace(discipline=4, halftones=frozenset(), halftone_links=frozenset())
    of = linework._painter(paint(), [item(7, -2001140), item(8, -2000151)], {9: (box(0, 0, 1, 1), 5.0)}, v, 5.0, 9.0, linework.Pale(v))
    (area, rgb, pattern), = of(7, -2001140)
    assert area.area == pytest.approx(4.0) and rgb == BLUE and pattern is None
    assert [f[1:] for f in of(8, -2000151)] == [(None, None)] and of(9, -2008000)[0][1] == GREY and of(10, -2008000) == []


def test_a_duct_is_painted_between_what_is_under_it_and_over_it():
    owner = lambda tag: linework._Segs(np.array([[(0, 0), (1, 0)]], float), np.zeros(1, int), [(tag, "", 0)])
    layer = lambda tag: (owner(tag), 0.5, (0.0, 0.0, 0.0), None, "")
    low, high = item(1, 0), item(3, 0)
    high.verts = high.verts + (0, 0, 8.0)
    lines, fills = linework._relooked([layer(3), layer(1), layer(2)], {}, [low, high], False,
                                      lambda tag, category, clear=None: [(box(0, 0, 1, 1), RED, None)], {2: (box(0, 0, 1, 1), 4.0)})
    assert [segs.table[0][0] for segs, *_rest in lines] == [1, 2, 3] and len(fills) == 3


def test_a_transparent_surface_still_prints_its_pattern_and_pale_in_a_background():
    p = paint(by_category={-2000151: 4})
    assert p.surface(None, 8, -2000151) == (None, (GREY, [CROSS]))
    (area, rgb, pattern), = p.of(item(8, -2000151), None, 5.0)
    assert area.area == pytest.approx(4.0) and rgb is None and pattern == (GREY, [CROSS])
    v = SimpleNamespace(discipline=4, halftones=frozenset(), halftone_links=frozenset())
    (_area, rgb, pattern), = linework._painter(p, [item(8, -2000151)], {}, v, 5.0, 9.0, linework.Pale(v))(8, -2000151)
    assert rgb is None and pattern == (linework.halftone(GREY), [CROSS])


def test_hatching_starts_from_the_anchor():
    xs, ys = linework._hatch_lines(box(0, 0, 1, 1), [CROSS], (0.0, 0.1))
    assert sorted(round(y0, 6) for y0, _y1 in ys) == [0.1, 0.35, 0.6, 0.85] and all(sorted(x) == [0.0, 1.0] for x in xs)
    ops, names = [], []
    linework._add_hatch(ops, names, [], [], GREY, 0.5)
    assert ops == names == []
    linework._add_hatch(ops, names, xs, ys, GREY, 0.5)
    assert len(ops) == len(names) == 1


def _stack(items, areas, cut=None, marks=()):
    layer = lambda tag: (linework._Segs(np.array([[(0, 0), (1, 0)]], float), np.zeros(1, int), [(tag, "", 0)]), 0.5, (0.0, 0.0, 0.0), None, "")
    lines, _fills = linework._relooked([layer(t) for t in [it.tag for it in items] + list(areas)], {}, items, False,
                                       lambda tag, category, clear=None: [(box(0, 0, 1, 1), RED, None)], areas, cut, marks)
    return [segs.table[0][0] for segs, *_rest in lines]


def _raised(tag, category, top):
    it = item(tag, category)
    it.verts = it.verts + (0, 0, top - it.verts[:, 2].max())
    return it


def test_a_shaft_the_plan_cuts_does_not_hide_the_duct_in_it():
    shaft, areas = _raised(1, -2000151, 12.0), {2: (box(0, 0, 1, 1), 10.0)}
    shaft.verts = np.concatenate([shaft.verts, shaft.verts - (0, 0, 12.0)])  # up from the floor
    assert _stack([shaft], areas) == [2, 1]  # by their tops
    assert _stack([shaft], areas, cut=5.0) == [1, 2]  # the shaft is seen from the cut down


def test_a_light_hung_over_the_cut_is_over_the_duct_under_it():
    light, areas = _raised(1, -2001120, 12.0), {2: (box(0, 0, 1, 1), 10.0)}
    assert _stack([light], areas, cut=5.0) == [2, 1]


def test_a_light_over_the_cut_is_filled_and_a_wall_over_it_is_not():
    v = SimpleNamespace(discipline=1, halftones=frozenset(), halftone_links=frozenset())
    of = linework._painter(paint(), [_raised(7, -2001120, 8.0), _raised(8, -2000011, 8.0)], {}, v, 5.0, 9.0, linework.Pale(v))
    assert [f[1] for f in of(7, -2001120)] == [BLUE] and of(8, -2000011) == []


def test_a_cut_representation_fills_only_what_the_cut_goes_through():
    from rvt_prt.elements import savedgraphics as sg

    class Solid:
        kind, category = "solid", None

        def __init__(self, points, conds=()):
            self.points, self.conds = points, conds
    tris = slab(0, 0, 1, 1, 0.0)
    flat = Solid([np.array([[0, 0, 0], [1, 0, 0], [1, 1, 1]], float)], (("dir", 6, False, (0.0, 0.0, 1.0), None),))
    mesh = tris.reshape(-1, 3).astype(np.float32), np.arange(6, dtype=np.int32).reshape(-1, 3)
    saved = sg.Saved("model.rvt", {8: (1, np.eye(4))}, {1: [flat]}, {(1, 0): mesh})
    p = paint(symbols=SimpleNamespace(saved=saved, place=np.eye(4)))
    v = SimpleNamespace(view_basis=((1, 0, 0), (0, 1, 0), (0, 0, 1)), detail_level=2)
    light = SimpleNamespace(tag=8, category=-2001120)
    assert p.of(light, v, -3.0, 9.0) == []  # hung over the cut
    assert len(p.of(light, v, 0.5, 9.0)) == 1


def test_a_risers_symbol_is_over_its_bend_and_under_what_stands_between():
    bend, plant, areas = _raised(3, -2008010, 14.0), _raised(4, -2001140, 11.0), {2: (box(0, 0, 1, 1), 10.0)}
    symbol = linework._Segs(np.array([[(0, 0), (1, 1)]], float), np.zeros(1, int), [("symbol", "", 0)])
    marks = [(2, (3,), (symbol, 0.5, (0.0, 0.5, 0.0), None, ""), None)]
    assert _stack([bend], areas, 5.0, marks) == [2, 3, "symbol"]
    assert _stack([bend, plant], areas, 5.0, marks) == [2, "symbol", 4, 3]
