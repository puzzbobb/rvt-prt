"""A title block's solid regions (annotate.draw_titleblock_fills), and a file's solid patterns."""
from types import SimpleNamespace as NS

import pytest

from rvt_prt import pdf
from rvt_prt.core import objgraph
from rvt_prt.elements import families, patterns, savedgraphics
from rvt_prt.render import annotate, state


def test_the_solid_pattern_is_the_one_without_lines(monkeypatch):
    pattern = lambda grids: NS(objects=[NS(name="FillPatternElem", fields={}), NS(name="FillPattern", fields={"m_gridsArr": grids})])
    monkeypatch.setattr(objgraph, "elements", lambda path, classes: [(20, pattern([1])), (68, pattern([]))])
    assert patterns.solid_ids("solid-ids.rvt") == {68}


@pytest.mark.parametrize("kept", [True, False])
def test_a_title_blocks_logo_is_filled_where_its_family_draws_it(monkeypatch, kept):
    logo = families.Styled([(0.1, 0.1, 0.0), (0.2, 0.1, 0.0), (0.2, 0.2, 0.0), (0.1, 0.2, 0.0)])
    logo.fill, logo.rings = (0.0, 0.0, 1.0), [list(logo)]
    line = families.Styled([(0, 0, 0), (1, 0, 0)])
    items = [(9, None, [line, logo], [], annotate.TITLE_BLOCKS, 1), (8, None, [logo], [], annotate.TITLE_BLOCKS, 2)]
    monkeypatch.setattr(state, "PEN_PATH", None)
    monkeypatch.setattr(state, "SHEET_ANNOTATIONS", items)
    monkeypatch.setattr(state, "DETAILS_BY_VIEW", ([], annotate.details_by_view([], [], items)) if kept else None)
    page = pdf.new_document().new_page(width=300, height=300)
    annotate.draw_titleblock_fills(page, NS(view_id=9))
    (got,) = page.get_drawings()
    assert got["fill"] == pytest.approx((0, 0, 1)) and got["rect"].x0 == pytest.approx(86.4) and got["rect"].y1 == pytest.approx(300 - 86.4)
    blank = pdf.new_document().new_page(width=300, height=300)
    assert annotate.draw_titleblock_fills(blank, NS(view_id=7)) == 0 and not blank.get_drawings()


def test_a_title_block_prints_what_its_saved_graphics_hold(monkeypatch):
    # its own line is the title block's (titleblock.read_symbol); a nested key plan's wall and arc
    # are added, an imported logo's fill too, whose edges name no line style
    line = lambda a, b: ([(*a, 0.0), (*b, 0.0)], 7)
    arc = ([(0.0, 0.0, 0.0), (0.5, 0.2, 0.0), (1.0, 0.0, 0.0)], 8)
    own = [line((0, 0), (3, 0)), line((1, 1), (2, 1)), arc, ([(0, 0, 0), (0, 1, 0)], -1)]
    ring = [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 1.0, 0.0]]
    frame = NS(name="GLine", fields={"m_endParams": [0.0, 3.0], "m_origin": [3.0, 0.0, 0.0], "m_dirVec": [-1.0, 0.0, 0.0]})
    variant = NS(name="InstanceInfo", fields={"m_symbolId": {"m_id": {"m_id64": 5}}})
    recs = NS(graph=lambda i: NS(objects=[variant] if i == 1 else [frame]))
    monkeypatch.setattr(families, "_own_curves", lambda path, sym: own if sym == 5 else None)
    monkeypatch.setattr(families, "_saved", lambda path: (None, {}))
    monkeypatch.setattr(savedgraphics, "own_fills", lambda link, sym: [[ring]])
    curves, fills = families._saved_title_block("title.rvt", recs, 1)
    assert [(len(c), c.style) for c in curves] == [(2, 7), (3, 8)] and curves[0][0] == (1, 1, 0)
    assert [(f.fill, f.rings) for f in fills] == [((0.0, 0.0, 0.0), [ring])]
    monkeypatch.setattr(families, "_own_curves", lambda path, sym: None)  # no saved graphics: the family documents stand
    assert families._saved_title_block("title.rvt", recs, 1) is None


def test_a_fill_is_known_by_its_box_wherever_it_is_placed():
    fill = families.Styled()
    fill.rings = [[(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, 2.0, 0.0)]]
    shifted = [[1, 0, 0, 3.0], [0, 1, 0, 4.0], [0, 0, 1, 0], [0, 0, 0, 1]]
    assert families._fill_box(fill, shifted) == (3.0, 4.0, 4.0, 6.0)
