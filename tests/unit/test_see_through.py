"""See-through surfaces in a ceiling plan (views.transparencies, linkgeom.sheer_surfaces): what lies
behind them is drawn fainter, by each element's share."""
import numpy as np
import pytest

from rvt_prt.geometry import linkgeom
from rvt_prt.geometry.linkgeom import Item
from rvt_prt.render import linework

CEILING, FLOOR, BEAM, DUCT = -2000038, -2000032, -2001320, -2008000
BOX = np.array([[0, 2, 1], [0, 3, 2], [4, 5, 6], [4, 6, 7], [0, 1, 5], [0, 5, 4], [1, 2, 6], [1, 6, 5], [2, 3, 7], [2, 7, 6],
                [3, 0, 4], [3, 4, 7]], np.int32)


def box(tag, category, x0, y0, x1, y1, zlo, zhi, cls="IfcCovering"):
    v = np.array([(x, y, z) for z in (zlo, zhi) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))], np.float32)
    return Item(cls, v, BOX, None, category, None, "", tag)


def strengths(items, transparencies, category):
    """{strength: length} of the lines along x of `category`'s elements in a ceiling plan cut at 8 ft."""
    sheer = linkgeom.sheer_surfaces(items, 8.0, 20.0, transparencies)
    proj = linkgeom.plan_lines(items, 8.0, 8.0, top=20.0, view_top=20.0, record=True, sheer=sheer, see_through=frozenset(transparencies))[1]
    out = {}
    for (p, q), owner, style in zip(proj, proj.owners, proj.styles):
        if owner[2] == category and abs(p[1] - q[1]) < 1e-6 and abs(p[1] - 4) < 1e-6:
            s = style.strength if isinstance(style, linkgeom.Faint) else 1.0
            out[s] = out.get(s, 0) + abs(p[0] - q[0]) / 2  # the box's lower and upper edge
    return out


def beam(category=BEAM):
    return box(1, category, 0, 4, 20, 5, 15, 16, "IfcBeam")


def test_a_beam_is_fainter_behind_a_ceiling_and_whole_beside_it():
    got = strengths([beam(), box(2, CEILING, 5, 0, 10, 10, 12, 12.4)], {CEILING: 0.4}, BEAM)
    assert got == pytest.approx({1.0: 15, 0.4: 5}, abs=0.02)


def test_a_ceiling_of_several_pieces_counts_once():
    got = strengths([beam(), *(box(2, CEILING, 0, 0, 20, 10, 12, 12.4) for _ in range(3))], {CEILING: 0.5}, BEAM)
    assert got == pytest.approx({0.5: 20}, abs=0.02)


def test_each_element_takes_its_share_and_a_see_through_floor_hides_nothing():
    over = [beam(), box(2, CEILING, 0, 0, 20, 10, 12, 12.4), box(3, FLOOR, 0, 0, 20, 10, 13, 13.4, "IfcSlab")]
    assert strengths(over, {CEILING: 0.5, FLOOR: 0.5}, BEAM) == pytest.approx({0.25: 20}, abs=0.02)
    assert strengths(over, {CEILING: 0.5}, BEAM) == {}  # the floor solid: it hides the beam


def test_a_duct_shows_whole_through_a_ceiling():
    got = strengths([beam(DUCT), box(2, CEILING, 0, 0, 20, 10, 12, 12.4)], {CEILING: 0.5}, DUCT)
    assert got == pytest.approx({1.0: 20}, abs=0.02)


def test_what_is_under_a_ceiling_is_whole():
    got = strengths([beam(), box(2, CEILING, 0, 0, 20, 10, 17, 17.4)], {CEILING: 0.5}, BEAM)
    assert got == pytest.approx({1.0: 20}, abs=0.02)


def test_behind_a_sloping_ceiling_only_where_it_is_lower():
    slope = np.array([[0, 0, 10], [20, 0, 20], [20, 10, 20], [0, 10, 10]], np.float32)  # level with the beam at 10 to 12 ft
    ceiling = Item("IfcCovering", slope, np.array([[0, 1, 2], [0, 2, 3]], np.int32), None, CEILING, None, "", 2)
    sheer = linkgeom.sheer_surfaces([ceiling], 8.0, 25.0, {CEILING: 0.5})
    line = lambda x0, x1: [([], (1, "", BEAM), None, np.array([[[x0, 5, 15], [x1, 5, 15]]], float))]  # noqa: E731
    assert [getattr(s, "strength", 1) for _i, _o, s, _g in linkgeom._through_sheer(line(1, 5), sheer)] == [0.5]
    assert [getattr(s, "strength", 1) for _i, _o, s, _g in linkgeom._through_sheer(line(14, 18), sheer)] == [1]


def test_faint_lines_are_told_apart_to_be_painted_first():
    linkgeom._Owned.owner, linkgeom._Owned.style = (1, "", BEAM), None
    segs = linkgeom._Owned([((0, 0), (1, 0))])
    linkgeom._Owned.style = linkgeom.Faint(7, 0.5)
    segs.append(((0, 1), (1, 1)))
    linkgeom._Owned.style = None
    whole, faint = linework._faint(segs)
    assert (len(whole), len(faint)) == (1, 1) and faint.styles == [linkgeom.Faint(7, 0.5)]
