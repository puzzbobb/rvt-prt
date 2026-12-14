"""A planar face's trimmed region triangulated by the extension (native/src/tri.rs) covers the
region GEOS's constrained Delaunay triangulation covers: the same area, no triangle outside it."""
import random

import numpy as np
import pytest
import shapely
from shapely.geometry import MultiPolygon, Polygon, box

from rvt_prt.elements import savedgraphics

native = pytest.importorskip("rvt_prt._native")
if not hasattr(native, "triangulate"):
    pytest.skip("the extension has no triangulate", allow_module_level=True)


def _star(rng, cx, cy, r, n):
    angles = sorted(rng.uniform(0, 2 * np.pi) for _ in range(n))
    return [(cx + r * rng.uniform(.4, 1) * np.cos(a), cy + r * rng.uniform(.4, 1) * np.sin(a)) for a in angles]


def _areas():
    rng = random.Random(4)
    out = [box(0, 0, 4, 2), box(0, 0, 4, 2).difference(box(1, .5, 2, 1.5)),  # a rectangle, a hole
           MultiPolygon([box(0, 0, 1, 1), box(3, 0, 4, 1)]),  # two parts
           Polygon([(0, 0), (4, 0), (4, 4), (0, 4)], [[(0, 0), (1, 2), (2, 1)]])]  # a hole touching its shell
    for _ in range(60):
        shell = Polygon(_star(rng, 0, 0, 10, rng.randint(3, 40))).buffer(0)
        hole = Polygon(_star(rng, rng.uniform(-2, 2), rng.uniform(-2, 2), 3, rng.randint(3, 12))).buffer(0)
        out.append(shell.symmetric_difference(hole) if rng.random() < .7 else shell)
    return [a for a in out if not a.is_empty]


@pytest.mark.parametrize("which", ["native", "geos"])
def test_triangles_cover_the_region(which, monkeypatch):
    if which == "geos":
        monkeypatch.setenv("RVT_PRT_PY_TRI", "1")
    areas = _areas()
    for area, uv in zip(areas, savedgraphics._triangulate(areas)):
        tris = shapely.polygons(uv.reshape(-1, 3, 2))
        assert abs(shapely.area(tris).sum() - area.area) <= 1e-9 * max(area.area, 1)
        assert shapely.union_all(tris).symmetric_difference(area).area <= 1e-9 * max(area.area, 1)


def test_the_two_agree_on_a_region_with_no_cocircular_points():
    tri = Polygon([(0, 0), (5, 1), (3, 4), (1, 3.2)])
    native_uv = savedgraphics._triangulate([tri])[0].reshape(-1, 3, 2)
    assert sorted(map(lambda t: tuple(sorted(map(tuple, t))), native_uv)) == sorted(
        map(lambda t: tuple(sorted(map(tuple, t))), shapely.get_coordinates(shapely.get_exterior_ring(
            shapely.get_parts(shapely.constrained_delaunay_triangles(tri)))).reshape(-1, 4, 2)[:, :3]))
