"""The extension's covered_spans finds savedgraphics._covered's spans to the bit: segments against
the triangles of the solids that may hide them, edge-on and clockwise triangles among them."""
import numpy as np
import pytest

from rvt_prt.elements import savedgraphics


def _sorted(spans, at):
    return [sorted(map(tuple, spans[at[j]:at[j + 1]].tolist())) for j in range(len(at) - 1)]


def test_native_covered_matches_numpy(monkeypatch):
    if savedgraphics._native_covered() is None:
        pytest.skip("native extension not built")
    rng = np.random.default_rng(7)
    solids = []
    for _ in range(5):
        t = rng.uniform(0, 10, (40, 3, 3))
        t[:4, 2] = t[:4, 0] + 0.5 * (t[:4, 1] - t[:4, 0])  # edge-on: a corner on the opposite edge
        t[4:8] = np.round(t[4:8])  # corners on a grid: segments along their edges
        solids.append(t)
    segs = rng.uniform(0, 10, (300, 2, 2))
    segs[:40] = np.round(segs[:40])
    segs[40:45, 1] = segs[40:45, 0]  # points
    over = rng.random((300, 5)) < 0.5
    over[:, 3] = False  # a solid none may be hidden by
    native = savedgraphics._covered(segs, over, solids)
    monkeypatch.setenv("RVT_PRT_PY_COVER", "1")
    numpy = savedgraphics._covered(segs, over, solids)
    assert len(native[0]) == len(numpy[0]) > 100
    assert native[1].dtype == np.intp and native[1].tolist() == numpy[1].tolist()
    assert _sorted(*native) == _sorted(*numpy)
