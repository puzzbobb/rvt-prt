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
