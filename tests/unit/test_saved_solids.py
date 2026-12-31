"""Walls, floors, roofs and ceilings as the solids Revit saved for them (linkgeom.saved_solids)."""
import numpy as np

from rvt_prt.elements import savedgraphics
from rvt_prt.geometry import linkgeom, sections

ROOF, WALL, CONDUIT = -2000035, -2000011, -2008132


def _box(lo, hi):
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    return np.array([[(hi if i & k else lo)[a] for a, k in enumerate((1, 2, 4))] for i in range(8)])


def _wedge():
    """A slab that slopes along x, each face with vertices of its own and every other triangle
    wound the wrong way, as saved solids are."""
    v = _box([0, 0, 0], [10, 6, 1])
    v[:, 2] += v[:, 0] * 0.4
    fa = linkgeom.BOX_FACES.copy()
    fa[::2] = fa[::2, ::-1]
    return v[fa].reshape(-1, 3), np.arange(36).reshape(-1, 3)


class _Link:
    """A stand-in for savedgraphics.Link: one element of `solids`, [(verts, faces, conditions)]."""

    def __init__(self, *solids):
        self.solids = solids

    def primitives(self, tag, edges=True):
        return [savedgraphics.Prim(c, "solid", [], solid=(tag, i, None)) for i, (_v, _f, c) in enumerate(self.solids)]

    def faces(self, prim):
        return len(self.solids[prim.solid[1]][1]) // 2

    def solid_mesh(self, prim):
        return self.solids[prim.solid[1]][:2]

    def drop_meshes(self):
        pass


def _item(cls, category, boxed=False):
    return linkgeom.Item(cls, _box([0, 0, 0], [10, 6, 5]), linkgeom.BOX_FACES, "", category, np.eye(4), "", 7, boxed=boxed)


def test_a_sloped_roof_takes_the_solid_revit_saved():
    roof = _item("IfcRoof", ROOF)
    v, f, whole = linkgeom._solid_of(_Link((*_wedge(), ())), roof)
    assert whole and len(v) == 8  # its faces' vertices shared again
    assert sections._closed(f, len(v))  # and wound alike
    got, = linkgeom._true_solids([roof], {7: (v, f, whole)})
    assert got.verts[:, 2].max() == 5 and got.verts[got.verts[:, 0] == 0][:, 2].max() == 1  # low at its eaves
    assert linkgeom._true_solids([roof], {}) == [roof]


def test_the_sheets_between_a_walls_layers_and_one_directions_solids_are_left_out():
    v, f = _wedge()
    sheet = (v[:6], np.arange(6).reshape(-1, 3), ())
    seen_from_above = (v + 50, f, (("dir", 8, True, (0.0, 0.0, 1.0), None),))
    got = linkgeom._solid_of(_Link(sheet, (v, f, ()), seen_from_above), _item("IfcWall", WALL))
    assert len(got[0]) == 8 and got[0].max() <= 10
    assert linkgeom._solid_of(_Link(sheet), _item("IfcWall", WALL)) is None


def _cracked(gap):
    """The wedge, its last face (two triangles) `gap` ft off the others."""
    v, f = _wedge()
    v = v.copy()
    v[-6:, 0] += gap
    return v, f, ()


def test_a_cracked_solid_replaces_a_box_only_or_a_roof_when_the_crack_is_a_hairline():
    hairline, wide = _Link(_cracked(0.001)), _Link(_cracked(0.1))
    assert linkgeom._solid_of(hairline, _item("IfcRoof", ROOF))[2]
    assert linkgeom._solid_of(wide, _item("IfcRoof", ROOF)) is None  # rvt-rs's shape stays
    # a wall's section must close: it is hatched, and hides what is under it
    assert linkgeom._solid_of(hairline, _item("IfcWall", WALL)) is None
    # any shape is better than a box, but it hides nothing
    wall = _item("IfcWall", WALL, boxed=True)
    v, f, whole = linkgeom._solid_of(wide, wall)
    assert not whole
    assert linkgeom._true_solids([wall], {7: (v, f, whole)})[0].boxed


def _rod(n=48, radius=0.5, length=20.0, degrees=25.0):
    """A round bar lying at an angle in plan, open at its ends, as saved."""
    t = np.arange(n) * 2 * np.pi / n
    ring = np.column_stack([np.zeros(n), radius * np.cos(t), radius * np.sin(t)])
    v = np.vstack([ring, ring + [length, 0, 0]])
    c, s = np.cos(np.radians(degrees)), np.sin(np.radians(degrees))
    i, j = np.arange(n), (np.arange(n) + 1) % n
    return v @ np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]]), np.vstack([np.column_stack([i, j, j + n]), np.column_stack([i, j + n, i + n])])


def test_a_conduit_at_an_angle_is_drawn_by_its_two_sides():
    box = _item("IfcCableCarrierSegment", CONDUIT, boxed=True)
    assert CONDUIT in linkgeom.TRUE_SOLIDS
    got, = linkgeom._true_solids([box], {7: linkgeom._solid_of(_Link((*_rod(), ())), box)})
    proj = np.array(linkgeom.plan_lines([got], -5.0, 5.0)[1])
    d = proj[:, 1] - proj[:, 0]
    sides = proj[np.hypot(*d.T) > 5]
    assert len(sides) == 2  # its outline, not the edges of its facets
    d = sides[:, 1] - sides[:, 0]
    np.testing.assert_allclose(np.hypot(*d.T), 20)
    np.testing.assert_allclose(np.abs(d[:, 1] / d[:, 0]), np.tan(np.radians(25)))
    across = sides[:, 0] @ [-np.sin(np.radians(25)), np.cos(np.radians(25))]
    np.testing.assert_allclose(np.sort(across), [-0.5, 0.5], atol=0.005)
