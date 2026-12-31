"""AutoCAD's Simplex, made from Hershey's strokes (model.strokefont), and CAD text set in it."""
from types import SimpleNamespace

import numpy as np
import pytest

from rvt_prt import pdf
from rvt_prt.core import paths
from rvt_prt.geometry.imports import Text
from rvt_prt.model import fonts, strokefont
from rvt_prt.render import cad


@pytest.fixture
def made(monkeypatch, tmp_path):
    """The font as made in an empty cache, no installed Simplex in its way."""
    caches = strokefont.file, fonts.file_for, fonts.font_object, fonts._advances
    monkeypatch.setattr(paths, "CACHE", tmp_path)
    monkeypatch.setattr(fonts, "registry", lambda: {})
    for c in caches:
        c.cache_clear()
    fonts.SUBSTITUTED.clear()
    yield fonts.font_object(("simplex", False, False))
    for c in caches:
        c.cache_clear()


def test_every_printable_character_is_there(made):
    chars = strokefont.glyphs()
    assert "".join(chars) == "".join(map(chr, range(32, 127)))
    assert not chars[" "][1] and all(chars[c][1] for c in chars if c != " ")
    assert all(made.has_glyph(ord(c)) for c in chars) and not fonts.SUBSTITUTED  # nothing to warn of


def test_its_proportions_are_those_of_revits_prints(made):
    _advance, (stem, *_rest) = strokefont.glyphs()["P"]
    assert (min(y for _x, y in stem), max(y for _x, y in stem)) == (0, pytest.approx(1522))
    assert made.ascender - made.descender == pytest.approx(1.4013, abs=0.001)


def test_cad_text_in_it_is_set_at_revits_size_and_baseline(made):
    """Revit's `Pantry`, a 26.59 point line: 19.0 points, its baseline 19.26 under its top."""
    page = pdf.new_document().new_page(width=400, height=400)
    v = SimpleNamespace(crop=(-1e3, -1e3, 1e3, 1e3), scale=1 / 864, offset=(100 / 864, 300 / 864))  # a point a foot
    wide = fonts.text_length("Pantry", ("simplex", False, False), 18.975)
    t = Text(("Pantry",), (0, 0), (1, 0), 0, 26.59, 4.83, wide, 26.59, ("simplex", False, False), 1)
    assert cad._text(page, v, t, np.zeros(2), np.array([1.0, 0.0]), (0, 0, 0)) == 1
    span = page.get_text("dict")["blocks"][0]["lines"][0]["spans"][0]
    assert span["size"] == pytest.approx(18.98, abs=0.03) and span["text"] == "Pantry"
    assert span["origin"] == pytest.approx((100, 100 + 19.26), abs=0.03)
