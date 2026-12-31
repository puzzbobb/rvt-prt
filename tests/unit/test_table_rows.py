"""The height of a revision table's rows (render.tables)."""
import pytest

from rvt_prt.elements.schedules import CellStyle
from rvt_prt.render import tables


@pytest.mark.parametrize("px, pt", [(18.0, 27.64), (12.0, 18.425), (9.0, 13.82)])
def test_a_trebuchet_row_follows_its_types_size(px, pt):
    style = CellStyle("Trebuchet MS", px)
    assert tables.row_pt(*tables.cell_font(style, None), style) == pytest.approx(pt, abs=0.01)


def test_rows_of_other_fonts_follow_the_size_printed():
    style = CellStyle("Arial", 12.0)
    assert tables.row_pt(*tables.cell_font(style, None), style) == pytest.approx(17.25)
