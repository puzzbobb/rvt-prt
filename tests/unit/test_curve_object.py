"""Unit tests for which curve object a CurveElem's record stands for."""
from types import SimpleNamespace as NS

from rvt_prt.elements.annotations import curve_object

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
