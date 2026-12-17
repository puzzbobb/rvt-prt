"""Unit tests for sheets as images (print -f png, jpg, tif: formats/image.py)."""
import pathlib

import numpy as np
import pytest

from rvt_prt import pdf
from rvt_prt.api import format_output
from rvt_prt.formats import image
from rvt_prt.settings import PrintSettings


def page_bytes():
    doc = pdf.new_document()
    page = doc.new_page(width=300, height=200)
    shape = page.new_shape()
    shape.draw_rect(pdf.Rect(20, 20, 120, 80))
    shape.finish(color=(1, 0, 0), fill=(0, 0, 1), width=2)
    shape.draw_line(pdf.Point(0, 0), pdf.Point(300, 200))
    shape.finish(color=(0, 0.5, 0), width=1)
    shape.commit()
    return doc.tobytes()


@pytest.mark.parametrize("fmt", ["png", "tif"])
@pytest.mark.parametrize("grey", [False, True])
def test_png_and_tiff_hold_the_page_as_drawn_whole_their_strips_unseen(tmp_path, fmt, grey):
    b = page_bytes()
    whole = pdf.open_document(b)[0].get_pixmap(dpi=144, colorspace=pdf.pymupdf.csGRAY if grey else pdf.pymupdf.csRGB,
                                               alpha=False)
    f = tmp_path / f"page.{fmt}"
    image.write(b, f, fmt, dpi=144, grey=grey)  # one strip
    got = pdf.pymupdf.Pixmap(str(f))
    assert (got.width, got.height, got.n, got.xres) == (600, 400, 1 if grey else 3, 144)
    assert got.samples == whole.samples
    image.write(b, f, fmt, dpi=144, grey=grey, strip_pixels=600 * 37)  # strips of 37 rows: 11 of them
    got = pdf.pymupdf.Pixmap(str(f))
    a, w = (np.frombuffer(p.samples, np.uint8).astype(int) for p in (got, whole))
    # MuPDF antialiases an edge a little differently in a strip: by a few levels, along the
    # diagonal's whole length, no more where strips meet
    assert (got.width, got.height) == (600, 400) and np.abs(a - w).max() <= 16


def test_a_jpeg_is_the_page_at_its_resolution(tmp_path):
    image.write(page_bytes(), tmp_path / "page.jpg", "jpg", dpi=72)
    got = pdf.pymupdf.Pixmap(str(tmp_path / "page.jpg"))
    assert (got.width, got.height, got.n) == (300, 200, 3)


def test_images_go_to_a_folder_beside_a_named_print_and_their_resolution_is_checked():
    fmts = ("pdf", "png")
    assert format_output("issue/set.pdf", "png", fmts) == (pathlib.Path("issue/set"), True)
    assert format_output("issue", "png", ("png",)) == (pathlib.Path("issue"), True)
    with pytest.raises(ValueError, match="image resolution"):
        PrintSettings.of(image_dpi=5)
