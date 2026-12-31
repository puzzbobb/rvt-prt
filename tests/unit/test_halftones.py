"""Categories a view draws in halftone (views.halftones), in its lines and annotation."""
from types import SimpleNamespace

import numpy as np
import pytest

from rvt_prt import pdf
from rvt_prt.elements import grids
from rvt_prt.geometry import linkgeom
from rvt_prt.model import pens, views
from rvt_prt.render import annotate, linework, state


def test_halftone_is_a_third_of_a_colours_strength():
    assert [round(c * 255) for c in linework.halftone((0, 0, 0))] == [0xAA] * 3
    assert [round(c * 255) for c in linework.halftone((0, 1, 0))] == [0xAA, 0xFF, 0xAA]


def test_a_views_halftones_are_read_with_their_builtin_ids(monkeypatch):
    """Built-in categories have negative ids, which objgraph.ref takes for no element."""
    from rvt_prt.core import objgraph
    ids = [{"m_id": {"m_id64": -2000220}}, {"m_id": {"m_id64": 41}}]
    graph = lambda *objects: SimpleNamespace(objects=[SimpleNamespace(name=n, fields=f) for n, f in objects])
    records = [(1, graph(("DBViewPlan", {}), ("GraphicOverrides", {"m_halftones": ids}))),
               (2, graph(("DBViewPlan", {}), ("GraphicOverrides", {"m_halftones": []}))), (3, graph(("DBView3d", {})))]
    monkeypatch.setattr(objgraph, "elements", lambda path, names: records)
    assert views._all_halftones("m") == {1: {-2000220, 41}}


def test_a_views_own_halftones_come_before_its_templates(monkeypatch):
    monkeypatch.setattr(views, "all_halftones", lambda path: {1: frozenset({5}), 2: frozenset({6})})
    assert views.halftones("m", 1, 2) == {5} and views.halftones("m", 3, 2) == {6} and views.halftones("m", 3) == frozenset()


def test_a_halftone_categorys_lines_are_pale_in_their_own_colour(monkeypatch):
    monkeypatch.setattr(state, "PEN_PATH", "m")
    for name, table in (("style_pens", {}), ("style_colours", {}), ("style_dashes", {}), ("category_dashes", {}),
                        ("category_colours", {-1: {pens.PROJECTION: (0, 1, 0)}})):
        monkeypatch.setattr(pens, name, lambda path, table=table: table)
    monkeypatch.setattr(pens, "category_width_pt", lambda *a: 0.5)
    segs = linkgeom._Owned()
    for element, category in ((1, -1), (2, -2)):
        linkgeom._Owned.owner = (element, "", category)
        segs.extend([((0, 0), (1, 1))])
    got = linework._by_pen(segs, pens.PROJECTION, 0.01, 0.1, "m", (0.0, 0.0, 0.0), frozenset({-1}))
    assert [c for _s, _w, c, _d in got] == [pytest.approx((2 / 3, 1, 2 / 3)), (0.0, 0.0, 0.0)]


DUCTS, LIGHTS, WALLS, GENERIC = -2008000, -2001120, -2000011, -2000151


def view(**kw):
    return SimpleNamespace(**{"halftones": frozenset(), "discipline": 4095, "halftone_links": frozenset(), **kw})


@pytest.mark.parametrize("discipline", linework.MEP_DISCIPLINES)
def test_a_services_view_draws_the_building_pale_and_every_service_not(discipline):
    pale = linework.Pale(view(discipline=discipline))
    assert WALLS in pale and GENERIC in pale and DUCTS not in pale and LIGHTS not in pale
    assert pale.building == linework.HALFTONE


@pytest.mark.parametrize("discipline", [1, 2, 4095, None])
def test_another_view_draws_only_what_it_lists_pale(discipline):
    pale = linework.Pale(view(discipline=discipline, halftones=frozenset({LIGHTS})))
    assert LIGHTS in pale and WALLS not in pale and pale.building == linework.BLACK


def test_a_link_the_view_halftones_is_pale_whole_and_another_as_the_model():
    v = view(halftone_links=frozenset({7}))
    assert DUCTS in linework.Pale(v, SimpleNamespace(link=7))
    assert WALLS not in linework.Pale(v, SimpleNamespace(link=8)) and WALLS not in linework.Pale(v, SimpleNamespace(link=None))


def test_a_views_link_sets_are_its_templates_where_it_has_none(monkeypatch):
    monkeypatch.setattr(views, "all_link_sets", lambda path: {2: (frozenset({7}), frozenset())})
    assert views.link_sets("m", 1, 2) == (frozenset({7}), frozenset()) and views.link_sets("m", 1) == (frozenset(), frozenset())


@pytest.mark.parametrize("halftones, grey", [(frozenset(), 0), (frozenset({annotate.GRIDS}), 0xAA)])
def test_a_grid_its_bubble_and_its_name_take_the_halftone(monkeypatch, halftones, grey):
    monkeypatch.setattr(state, "PLAN_VIEWS", {9})
    monkeypatch.setattr(state, "PEN_PATH", "m")
    monkeypatch.setattr(pens, "annotation_width_pt", lambda path, pen: {1: 0.51, 2: 0.71}[pen])
    monkeypatch.setattr(state, "GRID_TYPES", {})
    put = []
    monkeypatch.setattr(annotate, "put_text", lambda page, at, text, **kw: put.append(kw["color"]))
    grid = grids.Grid(1, "A", (0.0, 5.0), (10.0, 5.0), 3)
    kind = SimpleNamespace(end_length=0.0, head_half=(0.02, 0.02), head_curves=None, size_ft=0.01, dashes=None, font="Arial", pen=1, head_pen=2)
    monkeypatch.setattr(state, "GRID_TYPES", {3: kind})
    v = SimpleNamespace(view_id=9, view_basis=((1, 0, 0), (0, 1, 0), (0, 0, 1)), view_origin=(0, 0, 0), crop=(0, 0, 10, 10), scale=0.02,
                        offset=(0.1, 0.1), hidden_elements=frozenset(), halftones=halftones)
    page = pdf.new_document().new_page(width=300, height=300)
    assert annotate.draw_grids(page, [v], [grid]) == 1
    assert {round(d["width"], 2) for d in pdf.page_drawings(page)} == {0.51, 0.71}  # its line, its bubble
    inks = [d["color"] for d in pdf.page_drawings(page)] + put
    assert len(inks) >= 3 and all([round(c * 255) for c in ink] == [grey] * 3 for ink in inks), np.array(inks)
