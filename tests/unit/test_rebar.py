"""Rebar in plans: what of a bar lies inside another element is hidden (linkgeom._unobscured)."""
import numpy as np

from rvt_prt.geometry import linkgeom


def _box(lo, hi):
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    corners = np.array([[(hi if i & k else lo)[a] for a, k in enumerate((1, 2, 4))] for i in range(8)])
    return corners, linkgeom.BOX_FACES


def test_points_inside_a_closed_mesh_are_told_from_those_outside():
    v, f = _box([0, 0, 0], [2, 3, 1])
    pts = np.array([[1, 1, 0.5], [1, 1, 1.5], [3, 1, 0.5], [1.0, 1.5, 0.5], [0.5, 0.5, -0.1]])
    assert linkgeom._inside(pts, v, f).tolist() == [True, False, False, True, False]


def test_a_bar_inside_its_host_is_hidden_and_what_stands_out_of_it_drawn():
    v, f = _box([0, 0, 0], [10, 2, 2])
    hosts = [(v.min(axis=0), v.max(axis=0), v, f)]
    edges = np.array([[[1, 1, 1], [9, 1, 1]],          # along the beam, inside it
                      [[5, 1, 1.5], [5, 1, 3.5]],      # a dowel: its midpoint above the top
                      [[12, 1, 1], [14, 1, 1]]])       # beside it
    kept = linkgeom._unobscured(edges, hosts)
    assert kept.tolist() == edges[1:].tolist()
    assert linkgeom._unobscured(edges, []).tolist() == edges.tolist()
