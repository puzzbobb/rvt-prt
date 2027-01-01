"""A title block's solid regions (annotate.draw_titleblock_fills), and a file's solid patterns."""
from types import SimpleNamespace as NS

import pytest

from rvt_prt import pdf
from rvt_prt.core import objgraph
from rvt_prt.elements import families, patterns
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
