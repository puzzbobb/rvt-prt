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


def test_a_bold_substitute_is_widened_to_the_bolds_widths(without_verdana):
    assert fonts.widening("EN", ("Verdana", True, False)) == pytest.approx((0.683 + 0.847) / 2 / 0.5)


def test_notes_and_title_blocks_wrap_at_the_width_of_the_font_asked_for(without_verdana, not_installed):
    from rvt_prt.render import text
    wide = ("Verdana", False, False)  # "AAA AAA" is 7 x 0.5 drawn in its place, 6 x 0.684 + 0.352 in Verdana
    assert text.wrap("AAA AAA", 40.0, 10.0, ("Arial", False, False)) == ["AAA AAA"]
    assert text.wrap("AAA AAA", 40.0, 10.0, wide) == ["AAA", "AAA"]
    assert [[t for t, _f in line] for line in text.wrap_runs([("AAA AAA", wide)], 40.0, 10.0)] == [["AAA"], ["AAA"]]


def test_a_note_is_drawn_as_wide_as_in_the_font_asked_for(monkeypatch):
    page, font = pdf.new_document().new_page(width=400, height=400), ("Arial", False, False)
    put = annotate._placer(page, pdf.Point(20, 50), 0.0, 1.0, 20.0, (0, 0, 0))
    put(20, 50, "RISER", font)
    monkeypatch.setattr(annotate.fonts, "widening", lambda text, font: 1.2)
    put(20, 150, "RISER", font)
    (a0, _, a1, *_r), (b0, _, b1, *_s) = sorted(page.get_text("words"), key=lambda w: w[1])
    assert b0 == pytest.approx(a0, abs=0.5) and b1 - b0 == pytest.approx(1.2 * (a1 - a0), rel=0.02)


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


def _symbol_words(monkeypatch, sx, sy, flags=0x240, **kw):
    """(first word's x, its y, upright) of a symbol's text, the symbol mirrored by `sx`, `sy`."""
    monkeypatch.setattr(state, "PEN_PATH", None)
    page = pdf.new_document().new_page(width=400, height=400)
    text = families.FamilyText((0, 0, 0), (0, 1, 0), (1, 0, 0), [("CORE ROOM", False, False, 0, 0, None)], 20.0, "Arial", flags, None, **kw)
    annotate._draw_family(page, lambda p: (sx * p[0] + 200 / 864, sy * p[1] + 200 / 864), [], [text])
    lines = [ln for b in page.get_text("dict")["blocks"] for ln in b.get("lines", [])]
    return [("".join(s["text"] for s in ln["spans"]).strip(), ln["bbox"], ln["dir"]) for ln in lines]


def test_a_mirrored_symbols_text_reads_as_ever_in_its_mirrored_place(monkeypatch):
    (_t, plain, _d), = _symbol_words(monkeypatch, 1, 1)
    (_t, across, d), = _symbol_words(monkeypatch, -1, 1)
    (_t, down, e), = _symbol_words(monkeypatch, 1, -1)
    assert d == e == pytest.approx((1.0, 0.0), abs=1e-6)
    assert plain[0] == pytest.approx(200, abs=3) and across[2] == pytest.approx(200, abs=3)  # from the other side
    assert across[1] == pytest.approx(plain[1], abs=0.5)
    assert plain[1] > 195 and down[3] < 205  # below its place; above it


def test_a_symbols_note_wraps_at_its_box(monkeypatch):
    assert [t for t, *_r in _symbol_words(monkeypatch, 1, 1, width_ft=90 / 864)] == ["CORE", "ROOM"]
    assert [t for t, *_r in _symbol_words(monkeypatch, 1, 1, width_ft=200 / 864)] == ["CORE ROOM"]


@pytest.mark.usefixtures("not_installed")
@pytest.mark.parametrize("family, over, lines", [("Verdana", 0.57, 1), ("Verdana", 0.8, 2), ("Arial Narrow", 0.38, 1), ("Arial Narrow", 0.54, 2)])
def test_how_far_a_title_blocks_line_may_run_over_its_box(family, over, lines):
    from rvt_prt.render import text
    page = pdf.new_document().new_page(width=400, height=400)
    font = text.tb_font(False, False, family)
    text.draw_text_block(page, (0.1, 0.3), (text.true_len("Sheet Number", font, 10.0) - over) / 864, 0x240, [("Sheet Number", False, False)], 10.0, family)
    assert len({round(w[1]) for w in page.get_text("words")}) == lines


@pytest.mark.usefixtures("not_installed")
def test_a_title_blocks_text_is_whole_in_a_box_one_line_high():
    from rvt_prt.render import text
    font = text.tb_font(False, False, "Arial Narrow")
    wide = (text.true_len("Sheet Number", font, 10.0) - 0.54) / 864

    def lines(box_height, label=False):
        page = pdf.new_document().new_page(width=400, height=400)
        text.draw_text_block(page, (0.1, 0.3), wide, 0x240, [("Sheet Number", False, False)], 10.0, "Arial Narrow",
                             nominal=7.09, box_height=box_height, label=label)
        return len({round(w[1]) for w in page.get_text("words")})
    assert (lines(11.81), lines(23.62), lines(11.81, label=True)) == (1, 2, 2)


def test_a_box_a_line_higher_than_its_many_lines_has_one_broken():
    from rvt_prt.render import text
    page = pdf.new_document().new_page(width=600, height=600)
    words = [(f"line{k}", False, False) for k in range(11)] + [("one that breaks", False, False)]
    text.draw_text_block(page, (0.1, 0.6), 50 / 864, 0x240, words, 10.0, "Arial Narrow", nominal=7.09, box_height=13 * 11.81)
    assert len({round(w[1]) for w in page.get_text("words")}) == 13


def test_a_label_wraps_at_its_box_unless_its_values_keep_their_spaces():
    from rvt_prt.elements import families
    assert families._wrap_width({"m_lineWidth": 0.1667}) == 0.1667
    assert families._wrap_width({"m_lineWidth": 0.1667, "m_useNonBreakSpaces": True}) is None  # "Wrap between parameters only"
    assert families._wrap_width({"m_lineWidth": 0.1667, "m_bNoWrapping": True}) is None
    assert families._wrap_width({"m_lineWidth": 0.0}) is None


def test_a_labels_value_does_not_break_at_its_hyphens():
    from rvt_prt.render.text import wrap
    assert wrap("AB-CD-EF GH", 12, 10.0) == ["AB-", "CD-", "EF", "GH"]
    assert wrap("AB-CD-EF GH", 12, 10.0, hyphens=False) == ["AB-CD-EF", "GH"]
