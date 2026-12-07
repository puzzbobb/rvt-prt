"""Unit tests for placing images on a sheet: a PNG's raw pixels (and alpha) stored deflated from
the model's cache, the page the same as when the file writer deflates them."""
import numpy as np
import pymupdf
import pytest

from rvt_prt import pdf
from rvt_prt.core import diskcache
from rvt_prt.render import paper, state


def _png():
    pm = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 40), True)
    pm.clear_with(90)
    pm.set_rect(pymupdf.IRect(10, 10, 30, 30), (200, 30, 40, 128))  # a half-transparent red square
    return pm.tobytes("png")


def _page_pixels(model, png):
    state.PEN_PATH = model
    doc = pdf.new_document()
    page = doc.new_page(width=200, height=150)
    paper.place_image(page, pdf.Rect(20, 20, 180, 130), png)
    out = pymupdf.open("pdf", pdf.finished_bytes(doc, []))
    pix = out[0].get_pixmap(dpi=72)
    filters = [out.xref_get_key(x, "Filter")[1] for x in range(1, out.xref_length())
               if out.xref_is_stream(x) and out.xref_get_key(x, "Subtype")[1] == "/Image"]
    return np.frombuffer(pix.samples, np.uint8), filters


@pytest.fixture
def cache(tmp_path, monkeypatch):
    monkeypatch.setattr(diskcache, "DIR", tmp_path / "cache")
    model = tmp_path / "model.rvt"
    model.write_bytes(b"model")
    yield model
    state.PEN_PATH = None


def test_png_pixels_stored_deflated_from_the_cache(cache):
    png = _png()
    plain, _ = _page_pixels(None, png)  # no model: deflated by the file writer
    first, filters = _page_pixels(str(cache), png)  # deflated here, and kept
    assert filters == ["/FlateDecode", "/FlateDecode"]  # the pixels and their alpha
    assert list((diskcache.DIR).glob("model.rvt.image_*.pkl"))
    again, _ = _page_pixels(str(cache), png)  # from the cache
    assert np.array_equal(plain, first) and np.array_equal(first, again)
