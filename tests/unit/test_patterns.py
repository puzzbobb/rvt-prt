"""Unit tests for hatching a region with a fill pattern (patterns.hatch): its scanline clip
against GEOS's intersection of each pattern line with the region."""
import math
import random

import numpy as np
import pytest
import shapely
from shapely.geometry import LineString, Polygon, box

from rvt_prt.elements import patterns
from rvt_prt.elements.patterns import Grid


def _geos_runs(poly, g, anchor, scale):
    """Each pattern line of `g` clipped to `poly` with shapely, as (start, end) along the line
    from its base point: what hatch draws solid."""
    d = (math.cos(g.angle), math.sin(g.angle))
    n = (-d[1], d[0])
    off, sh = g.offset * scale, g.shift * scale
    o = (anchor[0] + g.origin[0] * scale, anchor[1] + g.origin[1] * scale)
    x0, y0, x1, y1 = poly.bounds
    corners = [(x0, y0), (x0, y1), (x1, y0), (x1, y1)]
    ks = [((c[0] - o[0]) * n[0] + (c[1] - o[1]) * n[1]) / off for c in corners]
    runs = []
    for k in range(math.floor(min(ks)), math.ceil(max(ks)) + 1):
        base = (o[0] + k * (sh * d[0] + off * n[0]), o[1] + k * (sh * d[1] + off * n[1]))
        ts = [(c[0] - base[0]) * d[0] + (c[1] - base[1]) * d[1] for c in corners]
        line = LineString([(base[0] + min(ts) * d[0], base[1] + min(ts) * d[1]),
                           (base[0] + max(ts) * d[0], base[1] + max(ts) * d[1])])
        for part in shapely.get_parts(line.intersection(poly)):
            if part.geom_type == "LineString" and not part.is_empty:
                (ax, ay), (bx, by) = part.coords[0], part.coords[-1]
                ta = (ax - base[0]) * d[0] + (ay - base[1]) * d[1]
                tb = (bx - base[0]) * d[0] + (by - base[1]) * d[1]
                runs.append((base[0] + min(ta, tb) * d[0], base[1] + min(ta, tb) * d[1],
                             base[0] + max(ta, tb) * d[0], base[1] + max(ta, tb) * d[1]))
    return _sorted(runs)


def _runs(poly, g, anchor=(0.0, 0.0), scale=1.0):
    dashes, _dots = patterns.hatch(poly, [g], anchor, scale)
    return _sorted([(p[0], p[1], q[0], q[1]) for p, q in dashes])


def _sorted(runs):
    """(N, 4) runs in one order whatever their last bits."""
    a = np.array(runs, float).reshape(-1, 4)
    return a[np.lexsort(np.round(a, 6).T[::-1])]


def _blob(rng, cx, cy, r, count):
    """A star-shaped polygon: `count` points around (cx, cy) at random radii, each in its own
    sector of the circle, so no two are more than half a turn apart and the outline is simple."""
    angles = [2 * math.pi * (i + rng.uniform(0, 0.8)) / count for i in range(count)]
    return [(cx + r * rng.uniform(0.3, 1) * math.cos(a), cy + r * rng.uniform(0.3, 1) * math.sin(a)) for a in angles]


def test_square_hatched_with_horizontal_lines():
    g = Grid(0.0, (0.0, 0.0), 0.0, 0.25, ())
    runs = _runs(box(0.1, 0.1, 0.9, 0.9), g)
    assert len(runs) == 3  # y = 0.25, 0.5, 0.75
    assert np.allclose(runs[:, 1], [0.25, 0.5, 0.75])
    assert np.allclose(runs[:, 0], 0.1) and np.allclose(runs[:, 2], 0.9)


@pytest.mark.parametrize("seed", range(40))
def test_solid_lines_match_geos_on_polygons_with_holes(seed):
    rng = random.Random(seed)
    outer = _blob(rng, 0, 0, 2.0, rng.randint(5, 14))
    hole = _blob(rng, rng.uniform(-0.2, 0.2), rng.uniform(-0.2, 0.2), 0.25, rng.randint(4, 7))
    poly = Polygon(outer, [hole]) if Polygon(outer).contains(Polygon(hole)) else Polygon(outer)
    if not poly.is_valid:
        pytest.skip("random outline crosses itself")
    g = Grid(rng.uniform(0, math.pi), (rng.uniform(-1, 1), rng.uniform(-1, 1)), rng.uniform(-0.1, 0.1),
             rng.uniform(0.02, 0.2) * rng.choice((1, -1)), ())
    anchor, scale = (rng.uniform(-5, 5), rng.uniform(-5, 5)), rng.choice((1.0, 0.5, 1 / 96))
    ours, geos = _runs(poly, g, anchor, scale), _geos_runs(poly, g, anchor, scale)
    assert ours.shape == geos.shape
    assert np.allclose(ours, geos, atol=1e-9)


def test_clipped_to_a_crop_in_pieces():
    """A region the crop splits in two (a MultiPolygon) is hatched in both pieces."""
    region = Polygon([(0, 0), (4, 0), (4, 1), (0, 1)]).intersection(
        box(-1, -1, 1.5, 2).union(box(2.5, -1, 5, 2)))
    assert region.geom_type == "MultiPolygon"
    g = Grid(math.pi / 4, (0.0, 0.0), 0.0, 0.1, ())
    ours, geos = _runs(region, g), _geos_runs(region, g, (0.0, 0.0), 1.0)
    assert ours.shape == geos.shape and np.allclose(ours, geos, atol=1e-9)


def test_dashes_follow_the_pattern_from_each_lines_base():
    """A dash / gap pattern starts again a period at a time from the line's base point, so a
    run's first dash may be cut by the region's edge."""
    g = Grid(0.0, (0.0, 0.5), 0.0, 1.0, (0.2, 0.3))  # one line, y = 0.5
    dashes, dots = patterns.hatch(box(0.1, 0.4, 1.0, 0.6), [g])
    xs = [(round(p[0], 9), round(q[0], 9)) for p, q in dashes]
    assert xs == [(0.1, 0.2), (0.5, 0.7)] and not dots


@pytest.mark.parametrize("seed", range(20))
def test_the_extensions_runs_are_numpys(seed, monkeypatch):
    """The extension's scanline (hatch.rs) gives numpy's runs bit for bit, on regions with holes,
    in pieces, and on a grid whose lines pass through the region's corners."""
    if patterns._native_spans() is None:
        pytest.skip("native extension not built")
    rng = random.Random(seed)
    outer = _blob(rng, 0, 0, 2.0, rng.randint(5, 30))
    hole = _blob(rng, rng.uniform(-0.2, 0.2), rng.uniform(-0.2, 0.2), 0.25, rng.randint(4, 7))
    poly = Polygon(outer, [hole]) if Polygon(outer).contains(Polygon(hole)) else Polygon(outer)
    if not poly.is_valid:
        pytest.skip("random outline crosses itself")
    poly = poly.union(box(3.0, -1.0, 4.0, 1.0))  # a second piece, its corners on the lines below
    grids = [Grid(rng.uniform(0, math.pi), (rng.uniform(-1, 1), rng.uniform(-1, 1)), rng.uniform(-0.1, 0.1),
                  rng.uniform(0.02, 0.2) * rng.choice((1, -1)), (0.1, 0.05)),
             Grid(0.0, (0.0, 0.0), 0.0, 0.25, ())]
    anchor, scale = (rng.uniform(-5, 5), rng.uniform(-5, 5)), rng.choice((1.0, 0.5, 1 / 96))
    native = patterns._spans(poly, grids, anchor, scale)
    monkeypatch.setenv("RVT_PRT_PY_HATCH", "1")
    assert patterns._native_spans() is None
    reference = patterns._spans(poly, grids, anchor, scale)
    assert len(native) == len(reference)
    for a, b in zip(native, reference):
        for x, y in zip(a[7:], b[7:]):  # rows, run starts, run ends
            assert x.dtype == y.dtype and np.array_equal(x, y)
