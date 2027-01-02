"""The annotation symbols nested in devices' families, drawn in plans at their size on paper."""
from types import SimpleNamespace as NS

import numpy as np
import pytest

from rvt_prt.elements import families
from rvt_prt.geometry.linkgeom import Item
from rvt_prt.model.viewports import Viewport
from rvt_prt.render import annotate, linework, state

DETECTORS = -2008087


@pytest.fixture
def drawn(monkeypatch):
    """draw_devices of one detector on a ceiling (9 ft, over a cut at 4) at (10, 20), turned a
    quarter: the sheet points its symbol's line from (0, 0) to (0.01, 0) paper feet runs through."""
    turned = np.array([[0, -1, 0, 10.0], [1, 0, 0, 20.0], [0, 0, 1, 9.0], [0, 0, 0, 1.0]])
    monkeypatch.setattr(families, "device_symbols", lambda path: ([(["line"], [])], {7: [(turned, 0x6000, 0)]}))
    out = []

    def family(page, place, curves, texts, pale=False, look=None):
        out.append([place((0, 0, 0)), place((0.01, 0, 0))])
        return 1
    monkeypatch.setattr(annotate, "_draw_family", family)
    monkeypatch.setattr(state, "HIDDEN", {})
    monkeypatch.setattr(state, "HIDDEN_FILTERS", {})
    monkeypatch.setattr(state, "FILTER_LOOKS", {})
    verts = np.array([[9.9, 19.9, 9.0], [10.1, 19.9, 9.0], [10.1, 20.1, 9.1]], np.float32)
    item = Item("FamilyInstance", verts, np.array([[0, 1, 2]], np.int32), None, DETECTORS, None, "", 7, own=7)
    symbols = NS(place=np.eye(4), saved=NS(path="model.rvt"))

    def draw(**view):
        out.clear()
        v = Viewport(1, "1", 0.0, (0, 0), (0, 0), 0.01, 3, 2)
        v.view_basis, v.view_origin, v.offset = ((1, 0, 0), (0, 1, 0), (0, 0, 1)), (0, 0, 0), (0, 0)
        v.crop, v.view_range, v.detail_level = (0, 0, 50, 50), (0.0, None, 4.0, 0.0, 12.0), 1
        v.halftones, v.halftone_links, v.discipline = frozenset(), frozenset(), None
        v.hidden_links = frozenset()
        v.phase, v.options, v.worksets, v.hidden_elements = None, None, None, frozenset()
        for k, value in view.items():
            setattr(v, k, value)
        linework.draw_devices(None, v, [([item], {}, symbols, [])])
        return [np.round(p, 6).tolist() for line in out for p in line]
    return draw


def test_a_devices_symbol_keeps_its_size_on_paper(drawn):
    # at 1:100 and at 1:50 the line is 0.01 ft long on the sheet, turned with its device
    assert drawn() == [[0.1, 0.2], [0.1, 0.21]]
    assert drawn(scale=0.02) == [[0.2, 0.4], [0.2, 0.41]]


def test_a_devices_symbol_shows_at_its_detail_levels_and_in_its_view(drawn, monkeypatch):
    assert drawn(detail_level=2)
    assert not drawn(detail_level=3)  # 0x6000: coarse and medium
    assert not drawn(crop=(0, 0, 5, 5))
    assert not drawn(hidden_elements={7})
    monkeypatch.setitem(state.HIDDEN, 2, {DETECTORS})
    assert not drawn()


def _stood(drawn, monkeypatch, category, zlo, zhi, link=None, **view):
    """draw_devices of one element of `category` between two heights, in the host or a `link`."""
    monkeypatch.setattr(families, "device_symbols", lambda path: ([(["line"], [])], {7: [(np.eye(4), 0xE000, 0)]}))
    verts = np.array([[0, 0, zlo], [1, 0, zlo], [1, 1, zhi]], np.float32)
    item = Item("FamilyInstance", verts, np.array([[0, 1, 2]], np.int32), None, category, None, "", 7, own=None if link else 7)
    monkeypatch.setattr(linework, "draw_devices", lambda page, v, _items, f=linework.draw_devices: f(
        page, v, [([item], {}, NS(place=np.eye(4), saved=NS(path="m.rvt"), link=link), [])]))
    return bool(drawn(**view))


FIXTURE, EQUIPMENT = -2001160, -2001350


def test_a_linked_models_symbols_are_drawn_unless_the_view_hides_the_link(drawn, monkeypatch):
    assert _stood(drawn, monkeypatch, FIXTURE, 1, 2, link=5)


def test_a_hidden_links_symbols_are_not_drawn(drawn, monkeypatch):
    assert not _stood(drawn, monkeypatch, FIXTURE, 1, 2, link=5, hidden_links=frozenset({5}))


def test_a_plumbing_fixture_above_the_cut_shows_no_symbol(drawn, monkeypatch):
    # Snowdon's M100: the eight floor drains of the storey above; Revit prints none
    assert not _stood(drawn, monkeypatch, FIXTURE, 9, 9)


@pytest.mark.parametrize("zlo, zhi, shown", [(8.08, 13.37, True), (8.08, 10.92, False), (18.83, 24.12, False)])
def test_a_ceiling_plan_has_what_rises_past_its_cut_from_under_its_top(drawn, monkeypatch, zlo, zhi, shown):
    # Snowdon's M202: a refrigerator, a dishwasher, and the refrigerator of the storey above
    got = _stood(drawn, monkeypatch, EQUIPMENT, zlo, zhi, reflected=True, view_range=(12.08, None, 12.08, 18.83, 18.83),
                 view_basis=((1, 0, 0), (0, 1, 0), (0, 0, -1)))
    assert got == shown


class _Graph:
    def __init__(self, objects):
        self.objects = [NS(name=n, fields=f) for n, f in objects]

    def target(self, _i, k):
        return k


def test_a_types_label_is_read_about_its_place():
    # a refrigerator's "REF.": its box, 774 by 384 hundredths of a millimetre, hung from its upper left
    rtf = b"{\\rtf1\\ansi{\\fonttbl{\\f0 Arial;}}\\pard\\qc\\fs19 REF.\\par}\0"
    text = {"m_arrRtfRawData": list(rtf), "m_modelOrigin": {"m_xyz": [-0.0124, 0.006, 0.0]}, "m_modelXUnitVec": {"m_xyz": [1.0, 0.0, 0.0]},
            "m_modelYUnitVec": {"m_xyz": [0.0, 1.0, 0.0]}, "m_layoutWidthHimetric": 774, "m_layoutHeightHimetric": 384, "m_keepReadable": True}
    g = _Graph([("FamilySymbol", {"m_pretaggingGNodes": [1], "m_pretaggingTranslations": [[0.0, -0.048, 0.0]]}),
                ("GFilter", {"m_subNodes": [2]}), ("GRichText", text)])
    recs = NS(cls=lambda sid: "FamilySymbol", graph=lambda sid: g)
    (label, at), = families.type_labels(recs, 3)
    assert label.lines[0][0] == "REF." and label.size_pt == 9.5 and label.family == "Arial" and label.readable
    assert at == (0.0, -0.048, 0.0) and label.origin[:2] == pytest.approx((0.0003, -0.0003), abs=1e-4)


@pytest.mark.parametrize("turn, readable, reads", [(0, True, (1, 0)), (90, True, (0, -1)), (180, True, (1, 0)), (270, True, (0, -1)),
                                                   (180, False, (-1, 0)), (270, False, (0, 1))])
def test_text_kept_readable_reads_along_the_sheet_or_up_it(turn, readable, reads):
    from rvt_prt import pdf
    page = pdf.new_document().new_page(width=200, height=200)
    c, s = np.cos(np.radians(turn)), np.sin(np.radians(turn))
    place = lambda p: (100 / 72 / 12 + p[0] * c - p[1] * s, 100 / 72 / 12 + p[0] * s + p[1] * c)
    text = families.FamilyText((0, 0, 0), (0, 1, 0), (1, 0, 0), [("DW", False, False)], 9.5, "Arial", 0x480, "centre", readable=readable)
    annotate._draw_family(page, place, [], [text])
    line, = (ln for b in page.get_text("dict")["blocks"] for ln in b.get("lines", []))
    assert line["dir"] == pytest.approx(reads, abs=1e-3)
    x0, y0, x1, y1 = line["bbox"]
    assert ((x0 + x1) / 2, (y0 + y1) / 2) == pytest.approx((100, 100), abs=1.5)  # about its middle either way
