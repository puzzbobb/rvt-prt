"""Unit tests for what makes prints faster without changing them: pages joined (pdf.joined_bytes),
no trim where nothing was decoded (memory.forget) or by growth where it is not measured (memory.trim), symbols decoded in helper processes
(savedgraphics._symbols), kept linework and its strokes."""
import multiprocessing
import pickle

import numpy as np
import pytest

from rvt_prt import pdf
from rvt_prt.core import memory
from rvt_prt.elements import savedgraphics


def _page(text):
    doc = pdf.new_document()
    doc.new_page(width=200, height=100).insert_text((20, 50), text, fontname="helv")
    return pdf.finished_bytes(doc, [])


def test_finished_pages_are_joined_in_order_with_their_bookmarks():
    joined = pdf.open_document(pdf.joined_bytes([_page("first"), _page("second")], [("A101", 1), ("A102", 2)]))
    assert [p.get_text().strip() for p in joined] == ["first", "second"]
    assert pdf.toc(joined) == {0: "A101", 1: "A102"}


def test_forget_trims_only_after_something_was_decoded(monkeypatch):
    trims = []
    monkeypatch.setattr(memory, "trim", lambda grown=0: trims.append(grown))
    monkeypatch.setattr(memory, "_DECODED", False)
    memory.forget("model.rvt")
    assert trims == []  # a warm print: nothing decoded, nothing to hand back
    memory.decoded()
    memory.forget("model.rvt")
    memory.forget("model.rvt")
    assert trims == [0]  # once, for what was decoded


def test_no_trim_by_growth_where_size_is_unknown(monkeypatch):
    collected = []
    monkeypatch.setattr(memory.gc, "collect", lambda generation=2: collected.append(generation))
    monkeypatch.setattr(memory, "_resident", lambda: 0)  # no /proc: the browser, macOS, Windows
    memory.trim(grown=64e6)
    assert collected == []  # after each cache: not known to have grown
    memory.trim()
    assert collected == [2]  # a model's caches done: collected everywhere, wholly


def test_a_trim_after_a_cache_collects_the_young_generations(monkeypatch):
    collected = []
    monkeypatch.setattr(memory.gc, "collect", lambda generation=2: collected.append(generation))
    monkeypatch.setattr(memory, "_resident", lambda: 10e9)
    monkeypatch.setattr(memory, "_TRIMMED_AT", 1e9)
    memory.trim(grown=64e6)
    assert collected == [1]  # what the build made, not everything the print holds


class _Link:
    """A stand-in for savedgraphics.Link: each symbol one solid, its mesh named by the symbol."""
    bodies = {}

    def primitives(self, sym):
        if sym % 7 == 0:
            raise ValueError("does not decode")
        return [savedgraphics.Prim((), "solid", [], category=1, solid=(sym, 0, None))]

    def solid_mesh(self, prim):
        return np.full((3, 3), prim.solid[0], dtype=float), np.array([[0, 1, 2]])


@pytest.mark.skipif("fork" not in multiprocessing.get_all_start_methods(), reason="no fork")
def test_symbols_decoded_in_helper_processes_are_those_decoded_here():
    link, syms = _Link(), list(range(1, 41))
    here = savedgraphics._symbols(link, syms, {}, 1)
    there = savedgraphics._symbols(link, syms, {}, 3)
    assert len(here) == len(there) == len(syms)
    for (ps, ms), (qs, ns) in zip(here, there):
        assert [p.solid[:2] for p in ps] == [q.solid[:2] for q in qs]
        assert list(ms) == list(ns)
        assert all(np.array_equal(ms[k][0], ns[k][0]) and ms[k][0].dtype == np.float32 for k in ms)
    assert here[6] == ([], {})  # symbol 7: what does not decode has no primitives


def test_kept_linework_reads_back_as_it_was_worked_out(tmp_path):
    from shapely.geometry import box

    from rvt_prt.geometry import linkgeom
    from rvt_prt.render import viewlines
    linkgeom._Owned.owner, linkgeom._Owned.style = (7, "Door", -2000023), 11
    cuts = linkgeom._Owned()
    cuts.append((np.array([0.0, 1.0]), np.array([2.0, 3.0])))
    linkgeom._Owned.owner, linkgeom._Owned.style = (8, "", -2000011), None
    cuts.extend(np.array([[[4.0, 5.0], [6.0, 7.0]]]))
    res = (cuts, linkgeom._Owned(), [("Concrete", box(0, 0, 1, 1))], {(1.0, 0.0, 0.0): cuts}, linkgeom._Owned())
    linkgeom._Owned.owner = linkgeom._Owned.style = None
    f = tmp_path / "view.pkl"
    viewlines.write(f, res)
    back = viewlines.read(f)
    assert isinstance(back[0], viewlines.Lines) and np.array_equal(np.asarray(back[0]), np.asarray(cuts))
    assert back[0].owners == [(7, "Door", -2000023), (8, "", -2000011)] and back[0].styles == [11, None]
    assert len(back[1]) == 0 and back[1].owners == []
    assert back[2][0][0] == "Concrete" and back[2][0][1].equals(box(0, 0, 1, 1))
    assert list(back[3]) == [(1.0, 0.0, 0.0)] and len(back[3][(1.0, 0.0, 0.0)]) == 2
    assert viewlines.read(tmp_path / "absent.pkl") is None
    f.write_bytes(pickle.dumps((("owned", None, [], []),) * 2 + ([], {}, ("plain", []))))
    assert viewlines.read(f) is None  # an earlier layout is worked out again


def test_strokes_formatted_together_are_each_as_formatted_alone():
    from rvt_prt.render import primitives
    rng = np.random.default_rng(3)
    strokes = [(rng.uniform(-500, 500, (n, 2)), rng.uniform(-500, 500, (n, 2)), (0.5, 0.0, 1.0), w, cap, dashes)
               for n, w, cap, dashes in ((3, 0.25, 1, None), (0, 1.0, 1, None), (5, 0.5, 0, "3 2"), (2, 0.7, 1, (4.0, 2.0)))]
    alone = []
    for x, y, colour, width, cap, dashes in strokes:
        primitives.stroke_segments(None, x, y, colour, width, cap, dashes, out=alone)
    assert primitives.stroke_ops(strokes) == "".join(alone) and alone[0].count(" l\n") == 3
    assert primitives.stroke_ops([strokes[1]]) == ""


def test_lines_by_pen_keep_each_element_and_pen_in_id_order(monkeypatch):
    from rvt_prt.geometry import linkgeom
    from rvt_prt.render import linework, state, viewlines
    from rvt_prt.model import pens
    monkeypatch.setattr(state, "PEN_PATH", "host.rvt")
    monkeypatch.setattr(pens, "category_width_pt", lambda path, cat, kind, scale: {-1: 0.5, -2: 0.25}.get(cat))
    monkeypatch.setattr(pens, "category_dashes", lambda path: {})
    segs = linkgeom._Owned()
    for k, (owner, style) in enumerate([((9, "", -1), None), ((4, "", -2), None), ((9, "", -2), None), ((4, "", -2), None),
                                        ((9, "", -1), None), (None, None), ((4, "", -2), 7)]):
        linkgeom._Owned.owner, linkgeom._Owned.style = owner, style
        segs.append(np.full((2, 2), float(k)))
    linkgeom._Owned.owner = linkgeom._Owned.style = None
    for given in (segs, viewlines.coded(segs)):
        got = linework._by_pen(given, pens.PROJECTION, 96, 0.1, colour=(0.0, 0.0, 0.0))
        assert [(int(s.arr[0, 0, 0]), len(s), w) for s, w, _c, _d in got] == [
            (5, 1, 0.1), (1, 3, 0.25), (0, 2, 0.5), (2, 1, 0.25)]
        assert [s.arr[:, 0, 0].tolist() for s, *_ in got] == [[5.0], [1.0, 3.0, 6.0], [0.0, 4.0], [2.0]]
        assert got[1][0].owners == [(4, "", -2)] * 3


def test_a_sheet_is_allowed_what_it_grew_by_last_time_or_a_heavy_sheets_share():
    from types import SimpleNamespace

    from rvt_prt.render import pool
    task = (0, SimpleNamespace(number="A101"), None, "pdf")
    assert pool._needs(task, {}) == pool.ROOMY
    assert pool._needs(task, {"A101": 100e6}) == pytest.approx(350e6)
    # not drawn before: as the most another sheet of the model grew by, up to ROOMY
    assert pool._needs(task, {}, most=40e6) == pytest.approx(260e6)
    assert pool._needs(task, {"A101": 100e6}, most=40e6) == pytest.approx(350e6)
    assert pool._needs(task, {}, most=3e9) == pool.ROOMY


def test_an_earlier_phase_is_meshed_where_elements_exist_only_before_the_last(monkeypatch):
    from rvt_prt.model import phases
    legends, existing, new = 10, 20, 30
    monkeypatch.setattr(phases, "project", lambda path: ([legends, existing, new], {}, {}))
    monkeypatch.setattr(phases, "elements", lambda path: {
        1: (existing, None),       # in the last phase: no extra export
        2: (existing, new),        # demolished in the last phase: exists in Existing
        3: (legends, legends),     # created and demolished in one phase: exists in none
        4: (new, None),
    })
    assert phases.earlier_phases("model.rvt") == [str(existing)]
    monkeypatch.setattr(phases, "elements", lambda path: {1: (existing, None), 3: (legends, legends)})
    assert phases.earlier_phases("model.rvt") == []
    monkeypatch.setattr(phases, "project", lambda path: ([new], {}, {}))
    assert phases.earlier_phases("model.rvt") == []


def test_a_plan_walks_only_the_elements_reaching_its_crop():
    from types import SimpleNamespace

    from rvt_prt.render import linework
    box = lambda x0, y0, x1, y1: SimpleNamespace(verts=np.array([[x0, y0, 0.0], [x1, y1, 3.0]]))
    items = [box(0, 0, 10, 10), box(100, 100, 110, 110), box(-30, 0, -21, 5), box(-7.5, 0, -6.5, 5)]
    # a view turned 90 degrees: its x along the model's y, its origin at (5, 5); crop 20 x 20
    v = SimpleNamespace(view_basis=((0.0, 1.0, 0.0), (-1.0, 0.0, 0.0), (0.0, 0.0, 1.0)), view_origin=(5.0, 5.0, 0.0),
                        crop=(-10.0, -10.0, 10.0, 10.0))
    kept = linework.in_crop(items, v)
    # in the crop; far away; 16 ft beyond its edge; 1.5 ft beyond it, within CROP_MARGIN
    assert kept == [items[0], items[3]]
    assert linework.in_crop(items[:1], v) is not None and linework.in_crop([], v) == []


def test_strokes_written_in_the_extension_are_pythons_text(monkeypatch):
    # every coordinate as Python's %.3f writes it: ties to even (k / 16), a ulp either side,
    # negative zeros, numbers past the fast path's 10^12, infinities and NaN
    import math

    from rvt_prt.render import primitives
    if primitives._native_text() is None:
        pytest.skip("the extension is not built")
    rng = np.random.default_rng(11)
    ties = np.arange(-4000, 4000) / 16.0
    special = [0.0, -0.0, -1e-9, 0.0005, -0.0005, 0.9995, -0.9995, 999999999999.9995, 1e300, -1e13, math.inf, -math.inf, math.nan]
    nums = np.concatenate([rng.uniform(-3000, 3000, 40000), rng.normal(0, 1e-3, 4000), ties,
                           np.nextafter(ties, np.inf), np.nextafter(ties, -np.inf), special])
    nums = np.concatenate([nums, np.zeros(-len(nums) % 4)]).reshape(-1, 2, 2)
    strokes = [(nums[k:k + 500, 0], nums[k:k + 500, 1], (0.2, 0.4, 0.6), 0.25 * (1 + k % 3), k % 2, "3 2" if k % 3 else None)
               for k in range(0, len(nums), 500)]
    native = primitives.stroke_ops(strokes)
    monkeypatch.setenv("RVT_PRT_PY_STROKES", "1")
    assert native == primitives.stroke_ops(strokes)


def test_details_are_grouped_by_their_view_in_their_order():
    from types import SimpleNamespace

    from rvt_prt.render import annotate
    regions = [SimpleNamespace(owner_view=v, element_id=i) for i, v in ((1, 10), (2, 20), (3, 10))]
    curves = [SimpleNamespace(owner_view=v, element_id=i) for i, v in ((4, 20), (5, 10), (6, 20))]
    items = [(v, None, [], [], -1, i) for i, v in ((7, 10), (8, 30), (9, 10))]
    by_region, by_curve, by_item, by_id = annotate.details_by_view(regions, curves, items)
    assert [r.element_id for r in by_region[10]] == [1, 3] and [c.element_id for c in by_curve[20]] == [4, 6]
    assert [i[5] for i in by_item[10]] == [7, 9] and list(by_item) == [10, 30]
    assert by_id[5] is curves[1] and annotate.details_by_view(None, None, None) == ({}, {}, {}, {})
