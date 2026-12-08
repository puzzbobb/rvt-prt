"""Unit tests for sections and elevations made faster without changing them: their linework kept
between prints (viewlines, linework._section_key), the grid's pairs (sections._Grid) and which
faces of a placed mesh can hide anything (sections._facing)."""
import numpy as np

from rvt_prt.geometry import linkgeom, sections


def test_kept_section_linework_reads_back_as_it_was_worked_out(tmp_path):
    from rvt_prt.render import viewlines
    linkgeom._Owned.owner, linkgeom._Owned.style = (7, "Window", -2000014), 11
    cuts = linkgeom._Owned()
    cuts.append((np.array([0.0, 1.0]), np.array([2.0, 3.0])))
    linkgeom._Owned.owner, linkgeom._Owned.style = (8, "", -2000011), None
    proj = linkgeom._Owned()
    proj.extend(np.array([[[4.0, 5.0], [6.0, 7.0]], [[1.0, 1.0], [2.0, 2.0]]]))
    linkgeom._Owned.owner = linkgeom._Owned.style = None
    f = tmp_path / "section.pkl"
    viewlines.write(f, (cuts, proj))
    back = viewlines.read(f)
    assert len(back) == 2 and all(isinstance(b, viewlines.Lines) for b in back)
    assert np.array_equal(np.asarray(back[0]), np.asarray(cuts)) and np.array_equal(np.asarray(back[1]), np.asarray(proj))
    assert back[0].owners == [(7, "Window", -2000014)] and back[0].styles == [11]
    assert back[1].owners == [(8, "", -2000011)] * 2 and back[1].styles == [None, None]


def test_a_sections_key_names_its_models_by_file_and_placement_and_its_view():
    from types import SimpleNamespace

    from rvt_prt.render import linework

    def source(path, dx):
        place = np.eye(4)
        place[0, 3] = dx
        return ([], {}, SimpleNamespace(saved=SimpleNamespace(path=path), place=place), None, None)

    v = SimpleNamespace(view_origin=(0.0, 0.0, 0.0), view_basis=((1.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, -1.0, 0.0)),
                        depth=(0.0, 100.0), crop=(0.0, 0.0, 10.0, 10.0), detail_level=2, phase=3)
    host, link, moved = source("a.rvt", 0.0), source("b.rvt", 0.0), source("b.rvt", 5.0)
    key = linework._section_key(v, [host, link], frozenset({-2000011}))
    assert key == linework._section_key(v, [host, source("b.rvt", 0.0)], frozenset({-2000011}))
    assert key != linework._section_key(v, [host, moved], frozenset({-2000011}))
    assert key != linework._section_key(v, [link, host], frozenset({-2000011}))  # the first source's styles are used
    assert key != linework._section_key(v, [host, link], frozenset())
    assert key != linework._section_key(SimpleNamespace(**{**vars(v), "phase": 4}), [host, link], frozenset({-2000011}))


def test_grid_pairs_are_every_pair_of_boxes_that_meet(monkeypatch):
    monkeypatch.setattr(sections._Grid, "LIMIT", 16)  # cells a box covers past which it is tried against all
    rng = np.random.default_rng(5)
    lo = rng.uniform(0, 100, (400, 2))
    hi = lo + rng.uniform(0, 3, (400, 2))
    hi[:5] = lo[:5] + 90  # too big for cells
    grid = sections._Grid(lo, hi)
    assert len(grid.big)
    for _ in range(2):  # the boxes in cells, worked out for the first wide query, used again
        qlo = rng.uniform(0, 100, (60, 2))
        qhi = qlo + rng.uniform(0, 4, (60, 2))
        qhi[:3] = qlo[:3] + 80  # wide queries
        q, b = grid.pairs(qlo, qhi)
        got = sorted(zip(q.tolist(), b.tolist()))
        meet = ((qlo[:, None, 0] <= hi[None, :, 0]) & (qhi[:, None, 0] >= lo[None, :, 0])
                & (qlo[:, None, 1] <= hi[None, :, 1]) & (qhi[:, None, 1] >= lo[None, :, 1]))
        assert got == sorted(zip(*(x.tolist() for x in np.nonzero(meet))))


def _box_mesh():
    v = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0], [0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1]], float)
    f = np.array([[0, 2, 1], [0, 3, 2], [4, 5, 6], [4, 6, 7], [0, 1, 5], [0, 5, 4],
                  [1, 2, 6], [1, 6, 5], [2, 3, 7], [2, 7, 6], [3, 0, 4], [3, 4, 7]])
    return v, f


def test_faces_of_a_mesh_placed_again_are_those_worked_out_afresh():
    v, closed = _box_mesh()
    open_ = closed[:-1].copy()
    rng = np.random.default_rng(2)
    for _ in range(6):
        q, _r = np.linalg.qr(rng.normal(size=(3, 3)))
        vv = v @ q.T + rng.normal(size=3)
        for fa in (closed, open_):
            fresh = sections._facing(vv, fa)
            assert np.array_equal(sections._facing(vv, fa, fa), fresh)
            assert np.array_equal(sections._facing(vv, fa, fa), fresh)  # remembered
    assert sections._CLOSED[id(closed)][1] and not sections._CLOSED[id(open_)][1]
    assert sections._facing(v, closed).sum() < len(closed)  # a closed box: only the faces toward the viewer
