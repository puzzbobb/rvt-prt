"""Unit tests for font choice: a fallback font for glyphs the named font lacks."""
import pytest

from rvt_prt.model import fonts


def test_ascii_keeps_its_font():
    assert fonts.covering("helv", "Level 1") == ("Arial", False, False)
    assert fonts.covering(("Trebuchet MS", True, False), "M101") == ("Trebuchet MS", True, False)


@pytest.mark.skipif(("noto sans cjk jp", False, False) not in fonts.registry(), reason="no Noto Sans CJK JP in fonts/")
def test_japanese_falls_back_to_noto():
    # a note of 2019/サンプル構造.rvt names Meiryo UI, which fonts/ does not hold
    assert fonts.covering(("Meiryo UI", False, False), "・スラブ  S") == ("Noto Sans CJK JP", False, False)
    assert fonts.text_length("スラブ", ("Meiryo UI", False, False), 10) == pytest.approx(30.0)


@pytest.fixture
def no_font_files(monkeypatch, tmp_path):
    """A fresh machine: no font files anywhere, the cache folder empty."""
    from rvt_prt.core import paths
    monkeypatch.setattr(paths, "CACHE", tmp_path)
    monkeypatch.setattr(fonts, "font_dirs", lambda: [])
    for f in (fonts.registry, fonts.file_for, fonts.font_object, fonts._builtin_file):
        f.cache_clear()
    yield
    for f in (fonts.registry, fonts.file_for, fonts.font_object, fonts._builtin_file):
        f.cache_clear()


def test_without_font_files(no_font_files):
    # Arial and its free substitutes missing: PyMuPDF's built-in Helvetica, Arial's metrics
    assert fonts.file_for(("Arial", False, False)) is None
    assert fonts.font_object(("Arial", True, False)).name == "Helvetica-Bold"
    # Japanese: PyMuPDF's built-in CJK font, written out as a file for DWFx
    assert fonts.covering(("Meiryo UI", False, False), "建築図") == (fonts.BUILTIN_CJK, False, False)
    assert fonts.file_for((fonts.BUILTIN_CJK, False, False)).endswith("cjk.ttf")
    assert fonts.text_length("スラブ", ("Meiryo UI", False, False), 10) > 0


def test_user_cache_folder(monkeypatch, tmp_path):
    from rvt_prt.core import paths
    if paths.sys.platform in ("win32", "darwin"):
        pytest.skip("XDG on Linux")
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    assert paths._user_cache() == tmp_path / "rvt-prt"


def test_a_character_no_readable_font_measures_is_half_an_em_wide_not_an_error():
    import pymupdf

    from rvt_prt import pdf

    class Unreadable:  # MuPDF's fallback font blanked, as in the browser version's PyMuPDF
        def text_length(self, text, fontsize):
            raise pymupdf.mupdf.FzErrorLibrary("FT_New_Memory_Face((null)): unknown file format")

    assert pdf.char_advance(Unreadable(), "⌀") == pdf.MISSING_ADVANCE
    assert pdf.char_advance(pdf.builtin_font("helv"), "A") == pytest.approx(0.667, abs=1e-3)


def _cff_font(glyphs=300):
    """An OpenType font with CFF outlines: A..Y, then glyphs from U+2200, each a triangle."""
    import io

    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.t2CharStringPen import T2CharStringPen
    names = [".notdef"] + [f"g{i}" for i in range(1, glyphs)]
    fb = FontBuilder(1000, isTTF=False)
    fb.setupGlyphOrder(names)
    fb.setupCharacterMap({(0x40 + i if i < 26 else 0x2200 + i): f"g{i}" for i in range(1, glyphs)})
    outlines = {}
    for k, g in enumerate(names):
        pen = T2CharStringPen(600, None)
        pen.moveTo((50, 0))
        pen.lineTo((50 + k % 500, 700))
        pen.lineTo((550, 0))
        pen.closePath()
        outlines[g] = pen.getCharString()
    fb.setupCFF("TestCFF-Regular", {"FullName": "Test CFF Regular"}, outlines, {})
    fb.setupHorizontalMetrics({g: (600, 50) for g in names})
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupNameTable({"familyName": "Test CFF", "styleName": "Regular", "psName": "TestCFF-Regular"})
    fb.setupOS2()
    fb.setupPost()
    out = io.BytesIO()
    fb.save(out)
    return out.getvalue()


def test_a_cff_font_left_whole_is_subset_to_the_glyphs_drawn_their_ids_kept():
    import numpy as np

    from rvt_prt import pdf
    doc = pdf.new_document()
    page = doc.new_page(width=300, height=100)
    pdf.embed_font(page, "FTest", buffer=_cff_font())
    pdf.insert_text(page, (20, 50), "ABC \u2240", fontname="FTest", fontsize=20)
    whole = pdf.open_document(pdf.document_bytes(doc))
    pdf._subset_cff(doc)  # as the library leaves a CID-keyed font it cannot subset (Noto Sans CJK)
    subset = pdf.open_document(pdf.document_bytes(doc))
    assert len(pdf.document_bytes(doc)) < len(pdf.document_bytes(whole)) / 2
    assert subset[0].get_text() == whole[0].get_text() and "ABC" in whole[0].get_text()
    assert subset[0].get_fonts()[0][3].endswith("+Test CFF Regular")
    assert np.array_equal(pdf.rasterise(subset[0], 72), pdf.rasterise(whole[0], 72))


@pytest.mark.skipif(("noto sans cjk jp", False, False) not in fonts.registry(), reason="no Noto Sans CJK JP in fonts/")
def test_a_page_with_text_in_noto_sans_cjk_embeds_a_subset_of_it():
    from rvt_prt import pdf
    doc = pdf.new_document()
    page = doc.new_page(width=300, height=100)
    pdf.embed_font(page, "FNoto", path=str(fonts.file_for(("Noto Sans CJK JP", False, False))))
    pdf.insert_text(page, (20, 50), "D - DIA ∅ スラブ", fontname="FNoto", fontsize=12)
    out = pdf.finished_bytes(doc, [])
    assert len(out) < 200_000  # the whole font is 16 MB
    assert pdf.open_document(out)[0].get_text().strip() == "D - DIA ∅ スラブ"
