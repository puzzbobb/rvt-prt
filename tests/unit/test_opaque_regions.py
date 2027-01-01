"""A hatched filled region's background: opaque or transparent (fills, annotate.draw_regions)."""
from types import SimpleNamespace

import numpy as np
import pytest

from rvt_prt import pdf
from rvt_prt.elements.fills import Region
from rvt_prt.elements.patterns import Grid
from rvt_prt.render import annotate


@pytest.mark.parametrize("opaque, under", [(True, 255), (False, 0)])
def test_an_opaque_regions_hatching_hides_what_is_under_it(opaque, under):
    page = pdf.new_document().new_page(width=200, height=200)
    shape = page.new_shape()
    shape.draw_rect(pdf.Rect(0, 0, 200, 200))
    shape.finish(color=None, fill=(0, 0, 0), width=0)
    shape.commit()
    corners = [(0, 0, 0), (0.2, 0, 0), (0.2, 0.2, 0), (0, 0.2, 0)]
    curves = {k: SimpleNamespace(points=[corners[k], corners[(k + 1) % 4]]) for k in range(4)}
    v = SimpleNamespace(view_id=9, view_basis=((1, 0, 0), (0, 1, 0), (0, 0, 1)), view_origin=(0, 0, 0), scale=1.0, offset=(0, 0))
    region = Region(1, 9, (0.0, 0.0, 0.0), list(range(4)), [Grid(0.0, (0, 0), 0.0, 0.05, ())], opaque=opaque)
    annotate.draw_regions(page, v, [region], curves)
    grey = np.asarray(pdf.rasterise(page, 72, gray=True))
    assert np.median(grey[60:160, 20:150]) == under and grey[10, 190] == 0


def test_a_loop_inside_a_region_is_a_hole_and_one_inside_that_an_island():
    square = lambda a, b: [((a, a), (b, a)), ((b, a), (b, b)), ((b, b), (a, b)), ((a, b), (a, a))]
    area = annotate._region_area(square(0.0, 1.0) + square(0.2, 0.8) + square(0.4, 0.6) + square(2.0, 3.0))
    assert area.area == pytest.approx(1 - 0.36 + 0.04 + 1)
    page = pdf.new_document().new_page(width=100, height=100)
    at = 1 / 864 * 100
    annotate._fill_polygons(page, [annotate._region_area([tuple((x * at, y * at) for x, y in s) for s in square(0.0, 1.0) + square(0.2, 0.8)])], (0.0, 0.0, 0.0))
    grey = np.asarray(pdf.rasterise(page, 72, gray=True))
    assert grey[50, 10] == 0 and grey[50, 50] == 255
