"""The solid colours of a view in the Consistent Colors style (surfaces.py, linework._relooked)."""
from types import SimpleNamespace

import numpy as np
import pytest
from shapely.geometry import box

from rvt_prt.geometry import surfaces
from rvt_prt.render import linework

RED, BLUE, GREEN, GREY = (1.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0), surfaces.DEFAULT


def slab(x0, y0, x1, y1, z):
    return np.array([[(x0, y0, z), (x1, y0, z), (x1, y1, z)], [(x0, y0, z), (x1, y1, z), (x0, y1, z)]], float)


def paint(**kw):
    p = object.__new__(surfaces.Paint)
    p.symbols, p.systems, p.faces, p._kept = SimpleNamespace(saved=None), {7: 70}, {}, {}
    p.colours = {1: (RED, 0.0), 2: (BLUE, 0.0), 3: (GREEN, 0.4), 4: (GREEN, 1.0)}
    p.by_system, p.by_category = {70: 2}, {-5: 3}
    p.__dict__.update(kw)
    return p


def test_a_system_types_material_goes_over_the_familys_then_the_categorys_then_grey():
    p = paint()
    assert p.rgb(1, 7, -5) == BLUE and p.rgb(1, 8, -5) == RED
    assert p.rgb(None, 8, -5) == pytest.approx((0.4, 1.0, 0.4)) and p.rgb(None, 8, -6) == GREY


def test_a_transparent_surface_fills_nothing_and_a_filters_transparency_goes_over_the_materials():
    p = paint()
    assert p.rgb(4, 8, -6) is None and p.rgb(1, 8, -6, 1.0) is None
    assert p.rgb(1, 8, -6, 0.4) == pytest.approx((1.0, 0.4, 0.4)) and p.rgb(None, 8, -6, 1.0) is None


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
    (area, rgb), = of(7, -2001140)
    assert area.area == pytest.approx(4.0) and rgb == BLUE
    assert of(8, -2000151) == [] and of(9, -2008000)[0][1] == GREY and of(10, -2008000) == []


def test_a_duct_is_painted_between_what_is_under_it_and_over_it():
    owner = lambda tag: linework._Segs(np.array([[(0, 0), (1, 0)]], float), np.zeros(1, int), [(tag, "", 0)])
    layer = lambda tag: (owner(tag), 0.5, (0.0, 0.0, 0.0), None, "")
    low, high = item(1, 0), item(3, 0)
    high.verts = high.verts + (0, 0, 8.0)
    lines, fills = linework._relooked([layer(3), layer(1), layer(2)], {}, [low, high], False,
                                      lambda tag, category, clear=None: [(box(0, 0, 1, 1), RED)], {2: (box(0, 0, 1, 1), 4.0)})
    assert [segs.table[0][0] for segs, *_rest in lines] == [1, 2, 3] and len(fills) == 3
