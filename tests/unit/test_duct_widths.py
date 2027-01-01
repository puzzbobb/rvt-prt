"""A duct's outline at its category's pen (model2d.width_pt)."""
from types import SimpleNamespace

import pytest

from rvt_prt.geometry import model2d
from rvt_prt.model import pens


def test_an_outline_has_its_categorys_pen_at_the_views_scale(monkeypatch):
    monkeypatch.setattr(pens, "table", lambda path: ({96: [0.0003, 0.0004, 0.0007, 0.001, 0.0015], 48: [0.0003, 0.0006, 0.0009, 0.0013, 0.0018]}, []))
    monkeypatch.setattr(pens, "category_pens", lambda path: {-2008000: {pens.PROJECTION: 5}, -2008020: {pens.PROJECTION: 4}})
    width = lambda name, scale: model2d.width_pt("model.rvt", SimpleNamespace(class_name=name), scale)
    assert width("Duct", 1 / 96) == pytest.approx(0.0015 * 864) and width("Duct", 1 / 48) == pytest.approx(0.0018 * 864)
    assert width("FlexDuct", 1 / 96) == pytest.approx(0.001 * 864)
    assert width("DuctFitting", 1 / 96) == 1.3 and width("Furniture", 1 / 96) == 0.86  # no pen in the file
    assert model2d.width_pt(None, SimpleNamespace(class_name="Duct"), 1 / 96) == 1.3
