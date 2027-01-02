"""Where a schedule's text stands in its cells, against Revit's own row lines in three models' prints."""
import pytest

from rvt_prt.elements.schedules import CellStyle
from rvt_prt.model import fonts
from rvt_prt.render import tables


def _has(family):
    return fonts._find(family, False, False)[1] == family


@pytest.mark.parametrize("family, px, high, below", [
    ("Arial", 12, 17.25, 12.60), ("Arial", 12, 30.0, 18.97),  # Snowdon's M002: a row, its title
    ("Trebuchet MS", 12, 18.43, 13.73), ("Trebuchet MS", 18, 27.64, 20.59), ("Trebuchet MS", 18, 30.0, 21.77),
    ("Arial Narrow", 9.4488, 13.755, 10.63), ("Arial Narrow", 11.34, 16.505, 12.53)])  # a 39-sheet MEP model's
def test_a_baseline_is_half_an_inset_and_an_ascent_down_its_row(family, px, high, below):
    if not _has(family):
        pytest.skip(f"needs {family}")
    style = CellStyle(family, px)
    assert tables.baseline((family, False, False), style.size_pt, high, style) == pytest.approx(below, abs=0.02)


@pytest.mark.parametrize("family, px, high", [("Arial", 12, 17.25), ("Arial Narrow", 9.4488, 13.755), ("Arial Narrow", 11.34, 16.505), ("Trebuchet MS", 18, 27.64)])
def test_a_row_is_as_high_as_its_types_own_size_makes_it(family, px, high):
    style = CellStyle(family, px)
    assert tables.row_pt(style.size_pt, (family, False, False), style) == pytest.approx(high, abs=0.01)


@pytest.mark.parametrize("px, pad", [(12, 2.70), (9.4488, 2.126), (7.559, 1.70)])
def test_the_inset_goes_by_the_types_size(px, pad):
    assert tables.inset(99, CellStyle("Arial", px)) == pytest.approx(pad, abs=0.01)
    assert tables.inset(12.5) == pytest.approx(2.70)  # its type not decoded: the size it prints at


def test_a_second_line_adds_a_row_less_its_insets():
    style = CellStyle("Arial Narrow", 13.2283)  # a heading of two lines, 35.54 in Revit's print
    font = ("Arial Narrow", False, False)
    grow, _pitch = tables.more_lines([((style.size_pt, font), style)])
    assert tables.row_pt(style.size_pt, font, style) + grow == pytest.approx(35.54, abs=0.02)
