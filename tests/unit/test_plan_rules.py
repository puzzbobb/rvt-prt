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


@pytest.mark.parametrize("cls, category", [("IfcBeam", BEAM), ("IfcColumn", COLUMN), ("IfcSanitaryTerminal", SINK)])
def test_a_floor_plan_leaves_out_what_ends_at_its_bottom(cls, category):
    assert _drawn([_item(cls, category, [0, 0, -2], [8, 1, 0])]) == {}
    assert category in _drawn([_item(cls, category, [0, 0, -2], [8, 1, 0.5])])


def test_a_floor_plan_keeps_the_floor_it_stands_on():
    assert FLOOR in _drawn([_item("IfcSlab", FLOOR, [0, 0, -1], [8, 8, 0])])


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


def test_a_floor_plan_hides_a_beam_under_the_wall_it_cuts_but_not_a_pipe():
    beam = _item("IfcBeam", BEAM, [1, 1, 1], [7, 2, 2])
    pipe = _item("IfcPipeSegment", PIPE, [1, 1, 1], [7, 2, 2])
    wall = _item("IfcWall", WALL, [0, 0, 0], [8, 3, 9], tag=2)
    over = linkgeom.cut_areas([wall], 4.0)
    assert BEAM in _drawn([beam])
    assert _drawn([beam], cut_over=over) == {}
    assert PIPE in _drawn([pipe], cut_over=over)
    assert linkgeom.cut_areas([wall._replace(boxed=True)], 4.0) == []  # only its record's box: not its shape


def test_an_overhead_element_that_starts_at_the_view_ranges_top_is_not_reached():
    assert linkgeom.beyond_any(9.5, 12, 4, 0, None, 10.0, True)
    assert not linkgeom.beyond_any(10.0, 12, 4, 0, None, 10.0, True)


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


def test_lines_outside_a_region_are_the_same_as_shapelys_difference():
    import shapely
    rng = np.random.default_rng(1)
    boxes = [shapely.box(x, y, x + w, y + h) for x, y, w, h in rng.uniform([0, 0, 0.3, 0.3], [20, 20, 5, 5], (30, 4))]
    region = shapely.union_all(boxes).difference(shapely.box(9, 9, 11, 11))
    shapely.prepare(region)
    segs = rng.uniform(-1, 26, (400, 2, 2))
    got = linkgeom._outside(segs, region)
    want = shapely.difference(shapely.linestrings(segs), region)
    for parts, g in zip(got, want):
        lengths = [np.hypot(*(q - p)) for p, q in parts]
        theirs = [x.length for x in getattr(g, "geoms", [g]) if x.length > 1e-9]
        assert np.allclose([x for x in lengths if x > 1e-9], theirs)


@pytest.mark.parametrize("category, drawn", [(-2008130, True), (-2008126, True), (-2001040, True), (-2008044, False)])
def test_trays_and_electrical_equipment_show_up_to_the_views_top_and_pipes_do_not(category, drawn):
    high = [_item("IfcBuildingElementProxy", category, [0, 0, 6], [8, 1, 7])]
    assert (category in _drawn(high, view_top=10.0)) is drawn
    assert _drawn(high, view_top=5.0) == {}  # above the view's top
