"""Unit tests for solid meshing (savedgraphics._solid_mesh): a solid's faces meshed with shapely
called once for them all are those meshed face by face, and the plain-Python ring chaining and
densifying make the numbers the array versions they replaced did."""
import math
import types

import numpy as np
import pytest

from rvt_prt.core import paths
from rvt_prt.elements import families, savedgraphics


def _solids(name):
    path = paths.ROOT / "oracle" / name
    link = savedgraphics.Link(path)
    syms = set()
    for t in families.instance_transforms(path):
        if t in link.bodies and (hit := link.instance(t)) is not None:
            syms.add(hit[0])
    return link, [p.solid[:2] for s in sorted(syms) for p in link.primitives(s) if p.kind == "solid"]


@pytest.mark.parametrize("name", ["test02/TestProject2.rvt", "testfamily/TestProject.rvt"])
def test_a_solids_faces_meshed_together_are_those_meshed_one_by_one(name):
    link, solids = _solids(name)
    assert solids
    curved = 0
    for sym, gi in solids:
        g = link.graph(sym)
        together = savedgraphics._solid_faces(g, gi, {})
        alone = []
        for fi in savedgraphics._faces(g, gi):
            try:
                alone.append(savedgraphics._face_triangles(g, fi, {}))
            except (ValueError, KeyError, IndexError, ZeroDivisionError):
                pass
            curved += savedgraphics._surface(g, fi, {}).curved
        assert len(together) == len(alone)
        for a, b in zip(together, alone):
            assert (a is None) == (b is None)
            if a is not None:
                assert np.array_equal(a[0], b[0]) and np.array_equal(a[1], b[1])
    assert curved  # a cylinder's faces among them


def _densify_arrays(uv, surf):
    """savedgraphics._densify as it was, in arrays."""
    a, b = uv[:-1], uv[1:]
    d = np.abs(b[:, 0] - a[:, 0])
    if surf.kind == "SurfRev":
        d = np.maximum(d, np.abs(b[:, 1] - a[:, 1]))
    k = np.maximum(1, np.ceil(d / savedgraphics.STEP)).astype(np.intp)
    seg = np.repeat(np.arange(len(k)), k)
    j = np.arange(len(seg)) - np.repeat(np.cumsum(k) - k, k) + 1
    t = np.where(j == k[seg], 1.0, j * (1.0 / k[seg]))[:, None]
    return np.vstack([uv[:1], a[seg] + t * (b[seg] - a[seg])])


@pytest.mark.parametrize("kind", ["CylSurf", "SurfRev"])
def test_an_edge_densified_in_python_is_as_densified_in_arrays(kind):
    rng = np.random.default_rng(7)
    surf = types.SimpleNamespace(curved=True, kind=kind)
    for n in range(2, 12):
        uv = rng.uniform(-2 * math.pi, 2 * math.pi, (n, 2))
        uv[n // 2] = uv[n // 2 - 1]  # a segment of no length
        assert np.array_equal(savedgraphics._densify(uv, surf), _densify_arrays(uv, surf))


def _chain_arrays(segs):
    """savedgraphics._chain as it was, in arrays."""
    for rev in (False, True):
        out = list(segs[0][::-1] if rev else segs[0])
        ok = True
        for s in segs[1:]:
            last = out[-1]
            if np.hypot(*(last - s[0])) < 1e-6:
                out.extend(s[1:])
            elif np.hypot(*(last - s[-1])) < 1e-6:
                out.extend(s[::-1][1:])
            else:
                ok = False
                break
        if ok and len(out) >= 3:
            return np.array(out)
    return None


def test_a_ring_chained_from_lists_and_arrays_is_as_chained_from_arrays():
    rng = np.random.default_rng(3)
    for trial in range(200):
        pts = rng.uniform(-5, 5, (rng.integers(3, 9), 2))
        ring = np.vstack([pts, pts[:1]])
        cuts = sorted(rng.choice(np.arange(1, len(ring) - 1), size=rng.integers(1, len(ring) - 2), replace=False))
        segs = [ring[a:b + 1] for a, b in zip([0, *cuts], [*cuts, len(ring) - 1])]
        segs = [s[::-1] if rng.random() < 0.4 else s for s in segs]  # some saved end first
        if trial % 7 == 0:
            segs.insert(1, segs[0][-1:].copy())  # a one-point edge
        if trial % 11 == 0:
            segs[-1] = segs[-1] + 1.0  # does not chain
        want = _chain_arrays(segs)
        got = savedgraphics._chain([s.tolist() if i % 2 else s for i, s in enumerate(segs)])
        assert (got is None) == (want is None)
        if want is not None:
            assert np.array_equal(got, want)
