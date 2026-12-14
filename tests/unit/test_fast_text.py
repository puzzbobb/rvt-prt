"""pdf.insert_text writes what PyMuPDF's page.insert_text writes, without its per-call costs."""
import pytest

from rvt_prt import pdf
from rvt_prt.render.text import font_alias

CASES = [
    dict(text="LEVEL 00", fontsize=10, color=None),
    dict(text="Ü – é 42 m²", fontsize=12.5, color=(0.75, 0.75, 0.75)),
    dict(text="UP", fontsize=7, rotate=90, color=(0, 0, 0)),
    dict(text="DOWN", fontsize=7, rotate=270),
    dict(text="FLIP", fontsize=7, rotate=180),
    dict(text="SQUEEZED", fontsize=9, morph="squeeze"),
    dict(text="TURNED", fontsize=9, morph="turn", color=(1, 0, 0)),
]


def _page(fast, font):
    doc = pdf.new_document()
    page = doc.new_page(width=600, height=400)
    name = font_alias(page, font)
    for k, case in enumerate(CASES):
        kw = dict(case)
        text = kw.pop("text")
        at = pdf.Point(40 + 30 * k, 60 + 40 * k)
        if kw.get("morph") == "squeeze":
            kw["morph"] = (at, pdf.Matrix(0.8, 0, 0, 1, 0, 0))
        elif kw.get("morph") == "turn":
            kw["morph"] = (at, pdf.Matrix(30))
        if fast:
            pdf.insert_text(page, at, text, fontname=name, **kw)
        else:
            page.insert_text(at, text, fontname=name, **kw)
    return doc, page


@pytest.mark.parametrize("font", ["helv", ("Arial Narrow", False, False), ("Trebuchet MS", True, False)])
def test_the_same_operators_as_pymupdf(font):
    (_d1, slow), (_d2, fast) = _page(False, font), _page(True, font)
    assert fast.read_contents() == slow.read_contents()


def test_a_font_not_known_to_the_page_goes_to_pymupdf():
    doc = pdf.new_document()
    page = doc.new_page(width=200, height=100)
    assert pdf.insert_text(page, (10, 50), "plain", fontname="helv", fontsize=10) == 1
    assert "plain" in page.get_text()
