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
