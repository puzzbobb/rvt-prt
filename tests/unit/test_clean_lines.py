"""Unit tests for clean lines (state.CLEAN_LINES): segments chained into polylines with mitred
corners, line patterns run on around corners (render.primitives.clean_ops)."""
import numpy as np

from rvt_prt.render import primitives, state


def segs(*pairs):
    """(x, y) (N, 2) arrays of segments ((x0, y0), (x1, y1))."""
    return (np.array([[a[0], b[0]] for a, b in pairs], float), np.array([[a[1], b[1]] for a, b in pairs], float))


def test_a_rectangle_drawn_in_four_pieces_is_one_closed_path():
    x, y = segs(((0, 0), (10, 0)), ((10, 10), (10, 0)), ((10, 10), (0, 10)), ((0, 0), (0, 10)))
    [(pts, closed)] = primitives.chains(x, y)
    assert closed and len(pts) == 5 and pts[0] == pts[-1]


def test_a_line_runs_straight_through_a_junction_and_twice_drawn_is_once():
    x, y = segs(((0, 0), (5, 0)), ((5, 0), (10, 0)), ((5, 0), (5, 5)), ((10, 0), (5, 0)), ((3, 3), (3, 3)))
    got = primitives.chains(x, y)
    assert [(p, c) for p, c in got] == [([[0.0, 0.0], [10.0, 0.0]], False), ([[5.0, 0.0], [5.0, 5.0]], False),
                                        ([[3.0, 3.0], [3.0, 3.0]], False)]  # the dot kept


def test_ends_a_hair_apart_meet():
    x, y = segs(((0, 0), (10, 0)), ((10.004, 0), (10.004, 10)))
    [(pts, closed)] = primitives.chains(x, y)
    assert len(pts) == 3 and not closed


def test_a_pattern_runs_on_around_a_corner():
    path = ([(0.0, 0.0), (10.0, 0.0), (10.0, 10.0)], False)
    dashes = primitives.path_dashes(path, (6.0, 2.0))  # half a dash first: 0-3, 5-11 (over the corner), 13-19
    assert [len(d) for d, _c in dashes] == [2, 3, 2]
    assert dashes[1][0] == [(5.0, 0.0), (10.0, 0.0), (10.0, 1.0)]
    assert dashes[2][0][-1] == (10.0, 9.0)


def test_clean_lines_join_strokes_alike_and_mitre_them(monkeypatch):
    a = segs(((0, 0), (10, 0)))
    b = segs(((10, 0), (10, 10)))
    strokes = [(*a, (0, 0, 0), 0.5, 1, None), (*b, (0, 0, 0), 0.5, 1, None)]
    revit = primitives.stroke_ops(strokes)
    assert revit.count(" m ") == 2 and " j " not in revit  # as Revit: each its own path
    monkeypatch.setattr(state, "CLEAN_LINES", True)
    clean = primitives.stroke_ops(strokes)
    assert clean.count("q ") == 1 and " 0 j " in clean
    assert "0.000 0.000 m 10.000 0.000 l 10.000 10.000 l\n" in clean
