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
