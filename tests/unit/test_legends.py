"""Legend components (geometry.legends), and legends on their sheets."""
from types import SimpleNamespace

import numpy as np

from rvt_prt import pdf
from rvt_prt.core import objgraph
from rvt_prt.elements import gelements, savedgraphics, titleblock
from rvt_prt.elements.savedgraphics import Prim
from rvt_prt.geometry import legends
from rvt_prt.model import layout, viewports, views
from rvt_prt.render import linework, state

HIGH, LOW = 4.0, 1.0  # the plate's height toward the viewer, and the lines' under it


def seg(*ends):
    return np.array(ends, dtype=float)


def component(detail_conditions=()):
    """A 2 x 2 ft plate over a line that runs a foot out from under it, placed 10 ft along."""
    corners = np.array([(0, 0, HIGH), (2, 0, HIGH), (2, 2, HIGH), (0, 2, HIGH)], dtype=float)
    plate = Prim((), "solid", [np.vstack([corners, corners[:1]])], 5)
    line = Prim(tuple(detail_conditions), "curve", [seg((1, 1, LOW), (3, 1, LOW))], 6)
    m = np.eye(4)
    m[0, 3] = 10.0
    return savedgraphics.Saved("m", {1: (2, m)}, {2: [plate, line]}, {(2, 0): (corners, np.array([[0, 1, 2], [0, 2, 3]]))})


def test_a_component_is_drawn_where_it_is_placed_without_its_hidden_lines():
    segments, styles = legends.lines(component(), 1)
    under = segments[[s == 6 for s in styles]]
    assert len(under) == 1
    np.testing.assert_allclose(sorted(under[0][:, 0]), [12, 13], atol=5e-3)  # what the plate covers is left out
    assert styles.count(5) == 4  # the plate's outline: not cut, though it stands above z = 0
    assert segments[:, :, 0].min() == 10


def test_the_detail_level_selects_its_lines():
    coarse = ("int", 3, False, None, (3, 1))
    assert 6 in legends.lines(component([coarse]), 1, detail=1)[1]
    assert 6 not in legends.lines(component([coarse]), 1, detail=3)[1]


def eid(n):
    return {"m_id": {"m_id64": n}}


def test_only_a_legends_own_components_are_read(monkeypatch):
    """The types' previews are LegendComponents too, in no view; a component of its own detail
    level keeps it, else takes its legend's."""
    def record(tag, view, detail):
        return tag, SimpleNamespace(objects=[SimpleNamespace(fields={
            "m_ownerDBViewId": eid(view), "m_componentType": eid(77), "m_detailLevel": detail})])
    seen = []
    link = SimpleNamespace(instance=lambda tag: (tag + 100, np.eye(4)), graph=lambda sym: object())
    monkeypatch.setattr(objgraph, "_class_index", lambda path: {"DBViewLegend": [9]})
    monkeypatch.setattr(objgraph, "elements", lambda path, classes: [record(1, 9, 0), record(2, -1, 0), record(3, 9, 3)])
    monkeypatch.setattr(savedgraphics, "Link", lambda path: link)
    monkeypatch.setattr(savedgraphics, "_style_categories", lambda path: {})
    monkeypatch.setattr(savedgraphics, "_symbol", lambda link, sym, styles: ([], {}))
    monkeypatch.setattr(gelements, "categories", lambda path: {77: -2000023})
    monkeypatch.setattr(views, "detail_level", lambda rf, path, view: 1)
    monkeypatch.setattr(legends, "lines", lambda saved, tag, detail: seen.append((tag, detail)) or (np.zeros((1, 2, 2)), [None]))
    got = legends._read(None, "m")
    assert [(c.element_id, c.category) for c in got[9]] == [(1, -2000023), (3, -2000023)] and list(got) == [9]
    assert seen == [(1, 1), (3, 3)]


def test_a_view_hides_a_components_category_or_the_component(monkeypatch):
    parts = [legends.Component(1, -2000023, np.array([[(0, 0), (1, 0)]], dtype=float), [None]),
             legends.Component(2, -2001060, np.array([[(0, 0), (0, 1)]], dtype=float), [None])]
    v = SimpleNamespace(view_id=9, view_basis=((1, 0, 0), (0, 1, 0), (0, 0, -1)), view_origin=(0, 0, 0), crop=(-9, -9, 9, 9),
                        scale=0.02, offset=(1, 1), hidden_elements=frozenset(), halftones=frozenset())
    page = pdf.new_document().new_page(width=100, height=100)
    monkeypatch.setattr(state, "PEN_PATH", None)
    monkeypatch.setattr(state, "HIDDEN", {})
    assert linework.draw_legend(page, v, {9: parts}) == 2
    assert linework.draw_legend(page, v, {8: parts}) == 0
    v.hidden_elements = frozenset({1})
    assert linework.draw_legend(page, v, {9: parts}) == 1
    monkeypatch.setattr(state, "HIDDEN", {9: frozenset({-2001060})})
    assert linework.draw_legend(page, v, {9: parts}) == 0


def test_a_legends_viewport_has_its_name_and_no_model(monkeypatch):
    """A legend names none of its viewports (it can be on many sheets): "view 9" was its title."""
    sheet = views.View(1, "Doors", "", {"number": "A601"}, drawing_id=5)
    legend = views.View(9, "Door Types", "", kind="DBViewLegend")
    port = viewports.Viewport(3, "", 0.0, (0, 0, 0), (0, 0, 0), 0.02, 5, 9)
    monkeypatch.setattr(views, "read", lambda rf, path: [sheet, legend])
    monkeypatch.setattr(viewports, "read", lambda rf, path: [port])
    monkeypatch.setattr(titleblock, "for_sheets", lambda rf, path, sheets: {})
    monkeypatch.setattr(layout, "_paper", lambda tb: (0.0, 0.0, (1.0, 1.0)))
    placed = layout._sheets(None, "m")[0].viewports[0]
    assert (placed.view_name, placed.title, placed.drafting) == ("Door Types", "Door Types", True)
