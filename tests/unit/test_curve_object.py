"""Unit tests for which curve object a CurveElem's record stands for."""
from types import SimpleNamespace as NS

from rvt_prt.elements.annotations import curve_object, curve_style

CENTRE = NS(name="GLine", fields={"m_endParams": [0.0, 0.0]})
ARC = NS(name="GArc", fields={"m_endParams": [0.0, 1.5]})
LINE = NS(name="GLine", fields={"m_endParams": [0.0, 2.0]})


class Graph:
    def __init__(self, objects, links=None):
        self.objects, self.links = objects, links or {}

    def target(self, i, ptr):
        return self.links.get((i, ptr))


def test_an_arc_is_its_arc_not_the_line_at_its_centre():
    assert curve_object(Graph([NS(name="CurveElem", fields={}), CENTRE, ARC])) is ARC


def test_the_drivers_curve_comes_first():
    driver = NS(name="CurveElemDriver", fields={"m_pCrv": "p"})
    assert curve_object(Graph([driver, LINE, ARC], {(0, "p"): 2})) is ARC


def test_a_line_is_its_line():
    assert curve_object(Graph([LINE])) is LINE


def test_a_detail_spline_is_its_spline_not_the_line_between_its_ends():
    spline = NS(name="GNurbSpline", fields={})
    driver, drawn = NS(name="CurveElemDriver", fields={"m_pCrv": "p"}), NS(name="MultilineData", fields={"m_oCrv": "q"})
    assert curve_object(Graph([driver, drawn, LINE, spline], {(0, "p"): 2, (1, "q"): 3})) is spline


def test_a_curve_without_a_style_takes_its_elements():
    ref = lambda i: {"m_id": {"m_id64": i}}
    curve = lambda style: NS(name="GLine", fields={"m_GInfo": {"m_categoryId": ref(style)}})
    graph = Graph([NS(name="CurveElem", fields={"m_categoryId": ref(70)})])
    assert (curve_style(graph, curve(-1)), curve_style(graph, curve(50))) == (70, 50)
    assert curve_style(Graph([NS(name="CurveElem", fields={"m_categoryId": ref(-1)})]), curve(-1)) is None
