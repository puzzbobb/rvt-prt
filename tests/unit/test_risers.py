"""An upright duct's section in plan (model2d._riser)."""
import math

import pytest
from shapely.affinity import rotate
from shapely.geometry import Point, box

from rvt_prt.geometry import model2d


@pytest.mark.parametrize("turn", [0, 25, 90, 155])
@pytest.mark.parametrize("across", [True, False])
def test_a_riser_is_turned_as_its_normal(turn, across):
    w, h = (4.0, 2.0) if across else (2.0, 4.0)
    want = rotate(box(-w / 2, -h / 2, w / 2, h / 2), turn, origin=(0, 0))  # the normal along its h
    normal = (-math.sin(math.radians(turn)), math.cos(math.radians(turn)), 0.0)
    x0, y0, x1, y1 = want.bounds
    got = model2d._riser((4.0, 2.0, False), normal, (x0, y0, 0), (x1, y1, 9))
    assert got.symmetric_difference(want).area < 1e-6


def test_a_round_riser_is_a_circle_and_one_that_fits_nothing_is_left_to_its_box():
    got = model2d._riser((2.0, 2.0, True), (1.0, 0.0, 0.0), (-1, -1, 0), (1, 1, 9))
    assert got.area == pytest.approx(4.0)  # a square one that fills its box
    turned = (math.sqrt(0.5), math.sqrt(0.5), 0.0)
    assert model2d._riser((2.0, 2.0, True), turned, (-1, -1, 0), (1, 1, 9)).symmetric_difference(Point(0, 0).buffer(1)).area < 1e-6
    assert model2d._riser((2.0, None, True), None, (-3, -3, 0), (3, 3, 9)) is None


def _duct(symbol, zmax=10.0, turn=0):
    shape = rotate(box(0, 0, 4, 2), turn, origin=(0, 0))
    return model2d.Footprint(1, "Duct", "", 0.0, zmax, shape, symbol=symbol)


def _lines(mark):
    return [sorted((round(x, 6) + 0.0, round(y, 6) + 0.0) for x, y in line) for line in mark[0]]


def test_a_risers_symbol_is_its_system_types():
    east, north = (1, 0, 0), (0, 1, 0)
    cross, one, half = (model2d.riser_mark(_duct(n), east, north, 20.0, False) for n in (2, 4, 7))
    assert _lines(one) == [[(0, 0), (4, 2)]] and _lines(cross) == [[(0, 0), (4, 2)], [(0, 2), (4, 0)]]
    assert half[0] == [] and {tuple(p) for p in half[1]} == {(0, 2), (0, 0), (4, 0)}  # the half at the lower left
    assert model2d.riser_mark(_duct(None), east, north, 20.0, False) is None and model2d.riser_mark(_duct(9), east, north, 20.0, False) is None


def test_a_symbol_is_read_on_the_sheet_not_in_the_model():
    # a view turned a quarter: its right is the model's north, its up the model's west
    (line,), _fill, _style = model2d.riser_mark(_duct(4), (0, 1, 0), (-1, 0, 0), 20.0, False)
    assert sorted(tuple(p) for p in line) == [(0, 2), (4, 0)]


def test_a_symbol_is_a_rise_where_the_duct_goes_on_above_the_view():
    style = lambda top, reflected: model2d.riser_mark(_duct(2), (1, 0, 0), (0, 1, 0), top, reflected)[2]
    assert style(8.0, False) == model2d.DUCT_RISE and style(12.0, False) == model2d.DUCT_DROP
    assert style(12.0, True) == model2d.DUCT_RISE  # a ceiling plan looks up at it
