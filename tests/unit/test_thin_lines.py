"""Unit tests for thin lines (state.THIN_LINES): every line of a page, and of the linework
recorded for DWFx, at one thin width (render/colours.apply, pdf.line_widths)."""
from rvt_prt import pdf
from rvt_prt.formats.drawing import Prim
from rvt_prt.model.pens import MIN_PT
from rvt_prt.render import colours, primitives, state
from rvt_prt.settings import PrintSettings


def page_with_lines(widths):
    doc = pdf.new_document()
    page = doc.new_page(width=200, height=200)
    for i, w in enumerate(widths):
        shape = page.new_shape()
        shape.draw_line(pdf.Point(10, 20 + 20 * i), pdf.Point(190, 20 + 20 * i))
        shape.finish(color=(1, 0, 0), width=w)
        shape.commit()
    x, y = [[10.0, 190.0]], [[150.0, 150.0]]
    primitives.stroke_segments(page, x, y, (0, 0, 1), 2.52)  # raw operators, as the model's lines
    primitives.stroke_segments(page, x, [[160.0, 160.0]], (0, 0, 1), 0)  # the thinnest the device draws
    page.insert_text(pdf.Point(20, 190), "3 w 4 w", fontsize=8)  # text is not a width
    return page


def widths(page):
    return [round(d["width"], 3) for d in pdf.page_drawings(page)]


def test_every_line_one_thin_width_but_the_thinnest_kept(monkeypatch):
    monkeypatch.setattr(state, "THIN_LINES", False)
    page = page_with_lines([0.5, 1.4])
    colours.apply(page)
    assert widths(page) == [0.5, 1.4, 2.52, 0]  # off: each its own
    monkeypatch.setattr(state, "THIN_LINES", True)
    colours.apply(page)
    assert widths(page) == [MIN_PT] * 3 + [0]
    assert "3 w 4 w" in pdf.page_text(page)


def test_recorded_linework_is_thin_too(monkeypatch):
    monkeypatch.setattr(state, "THIN_LINES", True)
    assert colours.prim(Prim([[(0, 0), (1, 1)]], "x", "", (0, 0, 0), 1.4)).width == MIN_PT
    assert colours.prim(Prim([[(0, 0), (1, 1)]], "x", "", None, 0.0, fill=(0, 0, 0))).width == 0.0  # a fill alone


def test_the_setting_sets_the_state(monkeypatch):
    monkeypatch.setattr(state, "THIN_LINES", False)
    PrintSettings.of(thin_lines=True).apply("dwfx")
    assert state.THIN_LINES
    PrintSettings.of().apply("pdf")
    assert not state.THIN_LINES
