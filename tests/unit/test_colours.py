"""Unit tests for Revit's print colour options (render/colours.py, pdf.grey_colours)."""
from rvt_prt import pdf
from rvt_prt.formats.drawing import Prim
from rvt_prt.render import colours, state
from rvt_prt.render.linework import HALFTONE


def page_with_colours():
    doc = pdf.new_document()
    page = doc.new_page(width=200, height=200)
    shape = page.new_shape()
    shape.draw_line(pdf.Point(10, 10), pdf.Point(100, 10))
    shape.finish(color=(1, 0, 0), width=1)
    shape.draw_rect(pdf.Rect(20, 20, 60, 60))
    shape.finish(color=None, fill=(0, 0, 1), width=0)
    shape.draw_rect(pdf.Rect(70, 70, 90, 90))
    shape.finish(color=HALFTONE, fill=(1, 1, 1), width=0.5)  # a halftone line, a masking white fill
    shape.commit()
    pdf.insert_text(page, pdf.Point(10, 150), "Level 1", fontsize=10, color=(0, 0.5, 0))
    return page


def drawn(page):
    paths = [(p.get("color") and tuple(round(c, 3) for c in p["color"]), p.get("fill") and tuple(round(c, 3) for c in p["fill"]))
             for p in pdf.page_drawings(page)]
    text = [s["color"] for b in pdf.page_text_dict(page)["blocks"] for line in b.get("lines", []) for s in line["spans"]]
    return paths, text


def test_colour_leaves_the_page_as_drawn(monkeypatch):
    monkeypatch.setattr(state, "COLOUR", "colour")
    page = page_with_colours()
    colours.apply(page)
    assert drawn(page)[0][0] == ((1.0, 0.0, 0.0), None)


def test_black_lines_blacken_lines_and_text_and_grey_fills(monkeypatch):
    monkeypatch.setattr(state, "COLOUR", "black")
    page = page_with_colours()
    colours.apply(page)
    paths, text = drawn(page)
    blue = round(0.114, 3)
    assert paths == [((0.0, 0.0, 0.0), None), (None, (blue,) * 3), ((0.667,) * 3, (1.0, 1.0, 1.0))]
    assert text == [0]  # black


def test_grayscale_greys_everything_by_its_luminance(monkeypatch):
    monkeypatch.setattr(state, "COLOUR", "grey")
    page = page_with_colours()
    colours.apply(page)
    paths, text = drawn(page)
    assert paths[0] == ((0.299,) * 3, None)
    assert text == [pdf.page_text_dict(page)["blocks"][0]["lines"][0]["spans"][0]["color"]] and text[0] != 0
    p = colours.prim(Prim([[(0, 0), (1, 1)]], colour=(0, 1, 0), fill=(1, 0, 0)))
    assert p.colour == (0.587,) * 3 and p.fill == (0.299,) * 3


def test_an_image_in_greys():
    import pymupdf  # the test builds its image directly
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 4, 4), False)
    pix.set_rect(pix.irect, (200, 30, 30))
    grey = pymupdf.Pixmap(pdf.grey_image(pix.tobytes("png")))
    assert grey.n == 1 and abs(grey.pixel(1, 1)[0] - round(0.299 * 200 + 0.587 * 30 + 0.114 * 30)) <= 2
