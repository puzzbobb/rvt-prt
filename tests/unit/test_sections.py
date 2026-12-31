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
                        depth=(0.0, 100.0), crop=(0.0, 0.0, 10.0, 10.0), detail_level=2, phase=3, options=None, hidden_elements=frozenset(), worksets=None)
    host, link, moved = source("a.rvt", 0.0), source("b.rvt", 0.0), source("b.rvt", 5.0)
    key = linework._section_key(v, [host, link], frozenset({-2000011}))
    assert key == linework._section_key(v, [host, source("b.rvt", 0.0)], frozenset({-2000011}))
    assert key != linework._section_key(v, [host, moved], frozenset({-2000011}))
    assert key != linework._section_key(v, [link, host], frozenset({-2000011}))  # the first source's styles are used
    assert key != linework._section_key(v, [host, link], frozenset())
    assert key != linework._section_key(SimpleNamespace(**{**vars(v), "phase": 4}), [host, link], frozenset({-2000011}))


def test_linework_is_kept_against_the_files_of_the_models_it_is_drawn_from(tmp_path, monkeypatch):
    # an edited link: a plan's linework of another model, and the kept folder, stay; that of the
    # edited model, and a section's drawn from it, are worked out again
    import os
    from types import SimpleNamespace

    from rvt_prt.core import diskcache
    from rvt_prt.render import linework, state, viewlines

    monkeypatch.setattr(diskcache, "DIR", tmp_path / "cache")
    monkeypatch.setattr(viewlines, "_FOLDER", {})
    host, link = tmp_path / "host.rvt", tmp_path / "link.rvt"
    host.write_bytes(b"h")
    link.write_bytes(b"l")
    place = np.eye(4)
    sources = [([], {}, SimpleNamespace(saved=SimpleNamespace(path=str(f)), place=place), None, None) for f in (host, link)]
    v = SimpleNamespace(view_origin=(0.0, 0.0, 0.0), view_basis=((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
                        depth=(0.0, 100.0), crop=(0.0, 0.0, 10.0, 10.0), detail_level=2, phase=3, options=None, hidden_elements=frozenset(), worksets=None)

    def plan(k):
        return linework._view_key(k, sources[k][2], v, -4.0, 4.0, frozenset(), None, (), 9.0, (1.0, 0.0, 0.0))

    old_pen, old_items = state.PEN_PATH, state.LINK_ITEMS
    state.PEN_PATH, state.LINK_ITEMS = str(host), sources
    try:
        keys = plan(0), plan(1), linework._section_key(v, sources, frozenset())
        folder = viewlines.folder()
        st = link.stat()
        os.utime(link, ns=(st.st_atime_ns, st.st_mtime_ns + 10**9))
        assert plan(0) == keys[0]
        assert plan(1) != keys[1]
        assert linework._section_key(v, sources, frozenset()) != keys[2]
        assert viewlines.folder() == folder
    finally:
        state.PEN_PATH, state.LINK_ITEMS = old_pen, old_items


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


def _plan(n):
    from rvt_prt.geometry import linkgeom
    proj = linkgeom._Owned()
    proj.extend(np.zeros((n, 2, 2)))
    return (linkgeom._Owned(), proj, [], {}, linkgeom._Owned())


def test_kept_linework_past_its_limit_loses_what_was_used_longest_ago(tmp_path, monkeypatch):
    import os

    from rvt_prt.render import viewlines
    monkeypatch.setattr(viewlines, "_SIZE", {})
    files = [tmp_path / f"{k}.pkl" for k in range(6)]
    for k, f in enumerate(files):
        viewlines.write(f, _plan(1000))
        os.utime(f, ns=(k * 10**9, k * 10**9))  # written one after another
    size = files[0].stat().st_size
    monkeypatch.setattr(viewlines, "file_for", lambda key: files[key])
    assert len(viewlines.kept(0, lambda: None)[1]) == 1000  # read: used now
    monkeypatch.setenv("RVT_PRT_VIEWS_MB", str(5.5 * size / 1e6))
    monkeypatch.setattr(viewlines, "_SIZE", {})
    viewlines.write(tmp_path / "new.pkl", _plan(1000))  # 7 files over a limit of 5.5: down to 90% of it
    assert sorted(f.name for f in tmp_path.glob("*.pkl")) == ["0.pkl", "4.pkl", "5.pkl", "new.pkl"]


def test_nothing_is_kept_of_a_view_no_element_reaches_nor_with_no_room(tmp_path, monkeypatch):
    from rvt_prt.render import viewlines
    f = tmp_path / "view.pkl"
    monkeypatch.setattr(viewlines, "file_for", lambda key: f)
    assert len(viewlines.kept(0, lambda: _plan(0), keep_empty=False)[1]) == 0 and not f.exists()
    viewlines.kept(0, lambda: _plan(2), keep_empty=False)
    assert f.exists()  # stairs' lines, say: kept
    f.unlink()
    viewlines.kept(0, lambda: _plan(0))
    assert f.exists()  # elements there, all hidden: kept
    f.unlink()
    monkeypatch.setenv("RVT_PRT_VIEWS_MB", "0")
    viewlines.kept(0, lambda: _plan(2))
    assert not f.exists()


def _scene(seed, n_segs=400, n_tris=300):
    rng = np.random.default_rng(seed)
    a = rng.uniform(0, 50, (n_segs, 3)) * [1, 1, -0.4]
    segs = np.stack([a, a + rng.normal(0, 4, (n_segs, 3))], axis=1)
    c = rng.uniform(0, 50, (n_tris, 3)) * [1, 1, -0.2]
    t = c[:, None, :] + rng.normal(0, 3, (n_tris, 3, 3))
    t[:5] = c[:5, None, :] + rng.normal(0, 30, (5, 3, 3))  # large: boxes over many cells
    t[5:40, 2] = t[5:40, 0] + (t[5:40, 1] - t[5:40, 0]) * 0.999  # slivers: slabs
    segs[:20] = t[40:60, :2]  # lines along triangles' edges, in their planes
    return segs, sections._triangles([t])


def test_lines_hidden_in_the_extension_are_those_hidden_in_python(monkeypatch):
    from rvt_prt.geometry.sections import _behind, _native_behind, _union
    if _native_behind() is None:
        import pytest
        pytest.skip("the extension has no behind_spans")
    for seed in range(4):
        segs, t = _scene(seed)
        sidx, tidx = np.arange(5, len(segs)), np.arange(len(t))
        got = {}
        for strip in (10**6, 60):  # one strip, and several
            monkeypatch.setattr(sections, "_STRIP", strip)
            for py in ("", "1"):
                monkeypatch.setenv("RVT_PRT_PY_BEHIND", py)
                hidden = _behind(segs, sidx, t, tidx, 2e-3, 1e-3)
                got[strip, py] = tuple(np.asarray(x).tolist() for x in _union(*(np.concatenate(a) for a in zip(*hidden))))
        assert got[10**6, ""] == got[10**6, "1"] == got[60, ""] == got[60, "1"]
        assert len(got[10**6, ""][0]) > 50  # something was hidden


def _cull_plain(box, kept, covers):
    """sections._cull without its shortcuts (points no cover reaches): every element with several
    covers over it has them taken from its box till nothing is left or none are."""
    import shapely
    gone = np.zeros(len(box), bool)
    tris = shapely.polygons(np.concatenate([c[0][0] for c in covers]))
    cz = np.concatenate([c[0][1] for c in covers])
    area = shapely.area(tris)
    for e, (x0, y0, x1, y1, z) in enumerate(box):
        if kept[e]:
            continue
        rest = shapely.box(x0 - sections._COVER_GAP, y0 - sections._COVER_GAP, x1 + sections._COVER_GAP, y1 + sections._COVER_GAP)
        over = [j for j in np.argsort(-area, kind="stable") if cz[j] > z + sections._COVER_GAP and tris[j].intersects(rest)]
        if len(over) == 1:
            gone[e] = tris[over[0]].covers(rest)
        elif 1 < len(over) <= sections._COVER_MAX:
            for j in over:
                rest = rest.difference(tris[j])
                if rest.is_empty:
                    gone[e] = True
                    break
    return gone


def test_elements_hidden_whole_are_those_the_covers_leave_nothing_of():
    # boxes behind tilings of triangles with holes, and some in front of them: the shortcuts
    # (sample points, a point of what is left no cover still to come reaches) change nothing
    rng = np.random.default_rng(5)
    for _ in range(4):
        corners = []
        for gx in range(8):
            for gy in range(8):
                if rng.random() < 0.15:
                    continue  # a hole in the tiling
                x, y = gx * 1.5, gy * 1.5
                a, b, c, d = (x, y), (x + 1.5, y), (x + 1.5, y + 1.5), (x, y + 1.5)
                corners += [(a, b, c), (a, c, d)]
        corners = np.array(corners, float)
        covers = [((corners, np.full(len(corners), 5.0)), 0)]
        lo = rng.uniform(-1, 11, (300, 2))
        size = rng.uniform(0.05, 4.0, (300, 2))
        box = np.column_stack([lo, lo + size, rng.choice([1.0, 9.0], 300)])
        kept = rng.random(300) < 0.1
        got = sections._cull(box, kept, covers)
        assert got.any() and not got.all()
        assert np.array_equal(got, _cull_plain(box, kept, covers))
