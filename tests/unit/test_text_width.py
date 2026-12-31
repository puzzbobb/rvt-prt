"""A tag's text as wide as Revit's: its type's Width Factor, and a substitute font widened to the family it stands for."""
from types import SimpleNamespace

import pytest

from rvt_prt import pdf
from rvt_prt.elements import families, titleblock
from rvt_prt.model import fonts
from rvt_prt.render import annotate, state


@pytest.fixture
def without_verdana(monkeypatch):
    real = fonts._find
    monkeypatch.setattr(fonts, "_find", lambda family, b, i: ("arial.ttf", "Arial") if family == "Verdana" else real(family, b, i))
    monkeypatch.setattr(fonts, "text_length", lambda text, font, size: 0.5 * len(text) * size)
    fonts.widening.cache_clear()
    yield
    fonts.widening.cache_clear()


def test_a_substitute_is_widened_to_the_familys_own_widths(without_verdana, monkeypatch):
    assert fonts.widening("00", ("Verdana", False, False)) == pytest.approx(0.636 / 0.5)
    assert fonts.widening("0\u4e00", ("Verdana", False, False)) == pytest.approx(0.636 / 0.5)  # by what is known of it
    assert fonts.widening("00", ("Arial", False, False)) == 1.0
    monkeypatch.setattr(fonts, "_find", lambda *a: ("verdana.ttf", "Verdana"))
    fonts.widening.cache_clear()
    assert fonts.widening("00", ("Verdana", False, False)) == 1.0


@pytest.mark.parametrize("value, factor", [(0.8, 0.8), (None, 1.0), (0.0, 1.0)])
def test_a_label_types_width_factor(value, factor):
    params = [] if value is None else [{"m_paramId": {"m_id": {"m_id64": titleblock.TEXT_WIDTH_SCALE}}, "m_value": value}]
    g = SimpleNamespace(objects=[SimpleNamespace(name="ParamValueSetDouble", fields={"m_paramSet": params})])
    assert families._width_factor(SimpleNamespace(graph=lambda i: g), 5) == factor
    assert families._width_factor(SimpleNamespace(graph=lambda i: g), None) == 1.0


def test_family_text_is_squeezed_about_its_anchor(monkeypatch):
    monkeypatch.setattr(state, "PEN_PATH", None)

    def extent(factor):
        page = pdf.new_document().new_page(width=400, height=400)
        text = families.FamilyText((0, 0, 0), (0, 1, 0), (1, 0, 0), [("Riser", False, False, 0, 0, None)], 20.0, "Arial", 0x480, None,
                                   width_factor=factor)
        annotate._draw_family(page, lambda p: (p[0] + 200 / 864, p[1] + 200 / 864), [], [text])
        x0, _y0, x1, _y1 = page.get_text("words")[0][:4]
        return x0, x1
    (a0, a1), (b0, b1) = extent(1.0), extent(0.8)
    assert b1 - b0 == pytest.approx(0.8 * (a1 - a0), rel=0.01) and b0 + b1 == pytest.approx(400, abs=0.5)
