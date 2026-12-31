"""What a plan's view range and the elements above a ceiling plan's cut leave out (linkgeom.plan_lines)."""
import numpy as np
import pytest

from rvt_prt.geometry import linkgeom

WALL, FLOOR, BEAM, COLUMN, PIPE, SINK = -2000011, -2000032, -2001320, -2001330, -2008044, -2001160


def _item(cls, category, lo, hi, tag=1):
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    v = np.array([[(hi if i & k else lo)[a] for a, k in enumerate((1, 2, 4))] for i in range(8)])
    return linkgeom.Item(cls, v, linkgeom.BOX_FACES, "", category, np.eye(4), "", tag)


def _drawn(items, **k):
    """The categories a plan of `items` draws lines of, and their total length."""
    res = linkgeom.plan_lines(items, k.pop("bottom", 0.0), k.pop("cut", 4.0), record=True, **k)
    out = {}
    for seg, owner in zip(res[1], res[1].owners):
        out[owner[2]] = out.get(owner[2], 0.0) + float(np.hypot(*(np.asarray(seg[0]) - np.asarray(seg[1]))[:2]))
    return out


def _ceiling(items, others=(), **k):
    hiders = linkgeom.ceiling_plan_hiders([*items, *others], 4.0, 10.0)
    return _drawn(items, top=10.0, view_top=k.pop("view_top", 10.0), hiders=hiders, **k)


def test_a_wall_of_another_model_hides_a_beam_over_it_but_not_a_pipe():
    beam = _item("IfcBeam", BEAM, [1, 1, 8], [7, 2, 9])
    pipe = _item("IfcPipeSegment", PIPE, [1, 1, 8], [7, 2, 9])
    wall = _item("IfcWall", WALL, [0, 0, 5], [8, 3, 7])
    assert _ceiling([beam], [wall]) == {}
    assert BEAM in _ceiling([beam])
    assert PIPE in _ceiling([pipe], [wall])


def test_a_wall_sweep_and_a_wall_the_view_hides_hide_nothing():
    beam = _item("IfcBeam", BEAM, [1, 1, 8], [7, 2, 9])
    assert BEAM in _ceiling([beam], [_item("IfcBuildingElementProxy", WALL, [0, 0, 5], [8, 3, 7])])
    wall = _item("IfcWall", WALL, [0, 0, 5], [8, 3, 7])
    assert linkgeom.ceiling_plan_hiders([wall], 4.0, 10.0, hidden={WALL}) == []


def test_what_lies_beyond_a_ceiling_plans_top_is_drawn_through_the_floor():
    # the view's own top at 7, its depth 10: a sink on the floor above, within the depth
    floor = _item("IfcSlab", FLOOR, [0, 0, 6.5], [8, 8, 7])
    sink = _item("IfcSanitaryTerminal", SINK, [1, 1, 7], [3, 3, 8], tag=2)
    assert SINK in _ceiling([floor, sink], view_top=7.0)
    assert SINK not in _ceiling([floor, sink], view_top=10.0)


def test_a_wall_the_ceiling_plan_cuts_hides_with_its_part_above():
    beam = _item("IfcBeam", BEAM, [1, 1, 8], [7, 2, 9])
    assert _ceiling([beam], [_item("IfcWall", WALL, [0, 0, 0], [8, 3, 7])]) == {}


def test_triangles_are_clipped_to_what_is_above_a_plane():
    t = np.array([[[0, 0, 0], [1, 0, 0], [0, 0, 2.0]], [[0, 0, 2], [2, 0, 2], [0, 2, 0.0]],
                  [[0, 0, 3], [1, 0, 3], [0, 1, 3.0]], [[0, 0, 0], [1, 0, 0], [0, 1, 0.0]]])
    up = linkgeom._above(t, 1.0)
    area = lambda x: np.linalg.norm(np.cross(x[:, 1] - x[:, 0], x[:, 2] - x[:, 0]), axis=1).sum() / 2
    assert len(up) == 4 and up[:, :, 2].min() >= 1.0
    assert area(up) == pytest.approx(0.25 + 0.75 * area(t[1:2]) + 0.5)
