"""Text measured on Revit's layout grid (model.gdi)."""
import struct

import pytest

from rvt_prt.model import fonts, gdi
from rvt_prt.render import text

FONT = ("Plain", False, False)


def _font_file(tables):
    head = struct.pack(">IHHHH", 0x00010000, len(tables), 0, 0, 0)
    at, directory, body = 12 + 16 * len(tables), b"", b""
    for tag, data in tables.items():
        directory += struct.pack(">4sIII", tag, 0, at + len(body), len(data))
        body += data
    return head + directory + body


def _metrics(em=1000, ascent=900, descent=200):
    return {b"head": b"\0" * 18 + struct.pack(">H", em) + b"\0" * 34, b"OS/2": b"\0" * 74 + struct.pack(">HH", ascent, descent)}


@pytest.fixture
def plain(monkeypatch):
    """A font of 1,000 units to the em whose "i" is 0.25 wide and every other character 0.51."""
    monkeypatch.setattr(gdi, "_file_tables", lambda font: ((1000, 900, 200, {43: (39, 10)}, {}, b""), True))
    monkeypatch.setattr(fonts, "text_length", lambda t, font, size: sum(0.25 if c == "i" else 0.51 for c in t) * size)
    monkeypatch.setattr(gdi, "exact", lambda font: True)
    for fn in (gdi.line_height, gdi._advance):
        fn.cache_clear()
    yield
    for fn in (gdi.line_height, gdi._advance):
        fn.cache_clear()


def test_a_printed_size_is_a_whole_number_of_pixels():
    assert [gdi.pixels(pt) for pt in (6, 8, 9.5, 10, 12.5, 25)] == [32, 43, 51, 53, 67, 133]


def test_a_line_is_as_high_as_its_fonts_table_says_at_its_size(plain):
    assert sum(gdi.line_height(FONT, 8.0)) == pytest.approx(49 * 72 / 384)  # the table's 39 + 10 at 43 pixels
    assert sum(gdi.line_height(FONT, 10.0)) == pytest.approx((48 + 11) * 72 / 384)  # none at 53: 47.7 and 10.6, rounded


def test_a_line_is_its_characters_whole_pixels_and_one(plain):
    assert gdi.width("aia", FONT, 10.0) == pytest.approx((27 + 13 + 27 + 1) * 72 / 384)
    assert gdi.width("", FONT, 10.0) == 0.0


def test_a_line_breaks_where_its_whole_pixels_pass_the_box(plain):
    # 1.02 em, 10.2 pt at 10 pt as printed; 55 pixels, 10.31 pt as laid out
    assert text.wrap("a a", gdi.width("a a", FONT, 10.0) + gdi.LAID_SLACK, 10.0, FONT) == ["a a"]
    assert text.wrap("a a", gdi.width("a a", FONT, 10.0) - 0.05, 10.0, FONT) == ["a", "a"]


def test_a_font_files_tables_are_read(tmp_path):
    vdmx = struct.pack(">HHH", 0, 1, 2) + bytes((1, 2, 1, 1)) + bytes((1, 1, 1, 1)) + struct.pack(">HH", 18, 28)
    vdmx += struct.pack(">HBB", 1, 43, 43) + struct.pack(">Hhh", 43, 99, -99) + struct.pack(">HBB", 1, 43, 43) + struct.pack(">Hhh", 43, 39, -10)
    hdmx = struct.pack(">HhI", 0, 1, 8) + bytes((43, 30, 5, 22, 30, 11, 0, 0))
    path = tmp_path / "plain.ttf"
    path.write_bytes(_font_file({**_metrics(), b"VDMX": vdmx, b"hdmx": hdmx, b"LTSH": struct.pack(">HHBB", 0, 2, 1, 60)}))
    em, ascent, descent, heights, widths, linear = gdi._tables(str(path))
    assert (em, ascent, descent, heights) == (1000, 900, 200, {43: (39, 10)})  # the square pixels' group
    assert list(widths[43][:4]) == [5, 22, 30, 11] and list(linear) == [1, 60]
    (tmp_path / "other.otf").write_bytes(b"OTTO" + b"\0" * 40)
    assert gdi._tables(str(tmp_path / "other.otf")) is None


@pytest.mark.skipif(fonts._find("Arial", False, False)[1] != "Arial", reason="needs Arial")
@pytest.mark.parametrize("size, hundredths_mm", [(6, 238), (8, 324), (9.5, 384), (10, 397), (12, 476), (12.5, 496), (14, 549), (15, 589),
                                                 (16, 635), (19, 748), (20, 787), (25, 986)])
def test_arials_lines_are_as_high_as_autodesks_sample_models_store_them(size, hundredths_mm):
    # TextNote m_height of one-line notes in the 2019 to 2023 samples and Snowdon Towers
    gdi.line_height.cache_clear()
    assert sum(gdi.line_height(("Arial", False, False), size)) * 2540 / 72 == pytest.approx(hundredths_mm, abs=1)


@pytest.mark.skipif(fonts._find("Arial", False, False)[1] != "Arial", reason="needs Arial")
def test_an_imported_texts_size_comes_of_its_lines_descent():
    gdi.em_of_height.cache_clear()
    arial = ("Arial", False, False)
    assert gdi.em_of_height(arial, 19 / 100) == pytest.approx(0.89)  # 81 and 19 pixels of Arial at 89
    assert gdi.em_of_height(arial, 19 / 101) == pytest.approx(91 / 101)
    assert gdi.em_of_height(arial, 0.25) is None  # no size of Arial's
    assert gdi.em_of_height(("No Such Font", False, False), 0.19) is None


def test_a_line_is_centred_by_its_laid_out_width(monkeypatch):
    from rvt_prt.render import text
    font, bold = ("Arial", False, False), ("Arial", True, False)
    monkeypatch.setattr(gdi, "exact", lambda f: True)
    monkeypatch.setattr(gdi, "_advance", lambda f, px, ch: 10)
    pixel = 72 / gdi.DPI
    assert text.set_len([("abc", font)], 10.0, 0.8, 5.0) == pytest.approx(31 * pixel * 0.8)
    assert text.set_len([("ab", font), ("c", bold)], 10.0, 1.0, 5.0) == pytest.approx(31 * pixel)  # one line, one more pixel
    monkeypatch.setattr(gdi, "exact", lambda f: f == font)
    assert text.set_len([("ab", font), ("c", bold)], 10.0, 1.0, 5.0) == 5.0  # not measured as Revit did: as printed


def test_a_text_all_of_one_style_is_laid_out_in_it():
    from rvt_prt.render.text import one_style
    bold, plain = ("A", True, False), ("B", False, False)
    assert one_style([bold, ("", False, False), bold]) == (True, False)  # a blank line has no say
    assert one_style([bold, plain]) == one_style([]) == one_style(None) == (False, False)
    assert one_style([("A b", True, False, 0, 0, [("A ", True, False), ("b", False, False)])]) == (False, False)


class _Glyphs:
    def has_glyph(self, code):
        return 1 if chr(code) == "i" else 2


def test_a_character_under_its_threshold_is_as_wide_as_its_instructions_leave_it(plain, monkeypatch):
    # LTSH: "i" scales from 60 pixels up, the rest at any size
    monkeypatch.setattr(gdi, "_file_tables", lambda font: ((1000, 900, 200, {}, {}, bytes((1, 60, 1))), True))
    monkeypatch.setattr(fonts, "font_object", lambda font: _Glyphs())
    monkeypatch.setattr(gdi, "_hinted", lambda font, px, glyph: 14.0)
    assert gdi.width("aia", FONT, 10.0) == pytest.approx((27 + 14 + 27 + 1) * 72 / 384)  # 53 pixels: 13 by rounding
    assert gdi.width("aia", FONT, 12.0) == pytest.approx((33 + 16 + 33 + 1) * 72 / 384)  # 64: it scales
    gdi._advance.cache_clear()
    monkeypatch.setattr(gdi, "_hinted", lambda font, px, glyph: None)  # the extension not here
    assert gdi.width("aia", FONT, 10.0) == pytest.approx((27 + 13 + 27 + 1) * 72 / 384)


@pytest.mark.skipif(fonts._find("Verdana", False, False)[1] != "Verdana", reason="needs Verdana")
@pytest.mark.parametrize("size, wider", [(8, "T"), (10, "I"), (13.5, "Iil")])
def test_verdanas_letters_are_as_wide_as_an_mep_models_notes_store_them(size, wider):
    font, px = ("Verdana", False, False), gdi.pixels(size)
    for c in "AEIMTailmt":
        assert gdi._advance(font, px, c) == round(fonts.text_length(c, font, 1.0) * px) + (c in wider)


def test_tab_stops_are_whole_pixels():
    assert gdi.tab_pt(369) == pytest.approx(98 * 72 / 384)  # 98.4 pixels, an MEP model's legends'
    assert gdi.tab_pt(720) == pytest.approx(36.0)
