"""A flex duct's corrugations (model2d.corrugations) along its stored spline."""
import numpy as np
import pytest

from rvt_prt.geometry import model2d


def _node(u, point, tangent):
    return {"m_iParametr": u, "m_iPoint": [*point, 0.0], "m_iTangent": [*tangent, 0.0]}


def test_strokes_cross_a_straight_duct_at_even_steps_ends_included():
    course = model2d._spline([_node(0, (0, 0), (1, 0)), _node(2, (2, 0), (1, 0))])
    strokes = model2d.corrugations(course, 0.5)  # 2 / 0.4375 = 4.57: five steps
    assert [round(p[0], 3) for p, _q in strokes] == [0.0, 0.4, 0.8, 1.2, 1.6, 2.0]
    assert all(p[0] == pytest.approx(q[0]) and abs(p[1] - q[1]) == pytest.approx(0.5) for p, q in strokes)


def test_strokes_follow_the_bend():
    k = np.pi / 2  # about a quarter circle of radius 1, from (1, 0) to (0, 1)
    course = model2d._spline([_node(0, (1, 0), (0, 1)), _node(k, (0, 1), (-1, 0))])
    strokes = np.array(model2d.corrugations(course, 0.5))
    assert np.linalg.norm(strokes.mean(axis=1), axis=1) == pytest.approx(1.0, abs=0.02)  # centred on the course
    along = strokes[:, 1] - strokes[:, 0]
    radial = strokes.mean(axis=1)
    assert np.abs(along[:, 0] * radial[:, 1] - along[:, 1] * radial[:, 0]).max() < 0.02  # square to it


def test_no_course_no_strokes():
    assert model2d._spline(None) is None and model2d._spline([_node(0, (0, 0), (1, 0))]) is None
    assert model2d.corrugations(np.zeros((3, 2)), 0.5) == ()
