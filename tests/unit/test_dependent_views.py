"""A dependent view shows what its primary view owns (View.m_primaryViewId)."""
from types import SimpleNamespace

import numpy as np
import pytest

from rvt_prt import pdf
from rvt_prt.model.layout import Placed, Sheet
from rvt_prt.render import annotate, state
from rvt_prt.render.primitives import owner

UNIT = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


def placed(view, primary, crop, offset):
    return Placed("1", "", 1 / 864, None, (0, 0), 0, offset, crop, (0.0, 0.0, 0.0), UNIT, view, primary_id=primary)


def test_what_a_viewport_shows_is_owned_by_its_view_or_its_primary():
    assert owner(placed(5, None, None, (0, 0))) == 5 and owner(placed(5, 3, None, (0, 0))) == 3
    assert owner(SimpleNamespace(view_id=5)) == 5


def test_two_dependent_views_on_a_sheet_each_draw_their_own_part(monkeypatch):
    for name, value in (("PEN_PATH", None), ("HIDDEN_FILTERS", {}), ("FILTER_LOOKS", {}), ("SYMBOL_VALUES", {}), ("DETAILS_BY_VIEW", None)):
        monkeypatch.setattr(state, name, value)
    at = lambda x: np.array([[1, 0, 0, x], [0, 1, 0, 50.0], [0, 0, 1, 0], [0, 0, 0, 1.0]])
    line = [(0.0, 0.0, 0.0), (10.0, 0.0, 0.0)]
    items = [(3, at(x), [line], [], -2000150, i) for i, x in enumerate((20.0, 120.0))]  # the primary's (3) two symbols
    left, right = placed(5, 3, (0, 0, 100, 100), (0.0, 0.0)), placed(6, 3, (100, 0, 200, 100), (0.0, 100 / 864))
    sheet = Sheet("1", "", {}, (300 / 864, 300 / 864), [left, right])
    page = pdf.new_document().new_page(width=300, height=300)
    annotate.draw_details(page, sheet, [], [], items)
    spots = sorted((round(d["rect"].x0), round(300 - d["rect"].y0)) for d in pdf.page_drawings(page))
    assert spots == [pytest.approx((20, 50), abs=1), pytest.approx((120, 150), abs=1)]
