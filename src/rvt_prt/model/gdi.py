"""Text as Revit lays it out: in whole pixels of a 384 dpi grid (four times the screen's 96), the
way Windows' GDI measures a font there, then set on the sheet at that size.

Read from what Revit stores of its own layout, in every model (TextNote m_height, m_maxWidth, which
are whole hundredths of a millimetre), 2019 to 2025's; 2017 and 2018's differ by a pixel or so at
some sizes (Arial's 8 pt line is 318 of them, not 324):

- a font's size is its printed size rounded to a whole pixel (10 pt is 53, 8 pt is 43);
- a line is as high as the font's VDMX table says at that size, else its OS/2 usWinAscent and
  usWinDescent, each rounded (all 17 sizes of Arial, Arial Narrow and Trebuchet MS with a table);
- a line is as wide as its characters' advances, each rounded to a whole pixel (the font's hdmx
  table's where it has the size), and a pixel;
- a text type's Width Factor squeezes the line so laid out.

Verdana played no part in finding this: with its own file (2.43), an MEP model's 3,086 Verdana notes are as high
as the rule has them in all but 14, and of as many lines in all but 7.

So a line's height is not a constant of its font: Arial's is 1.125 of its size at 10 pt, 1.148 at 8
and 1.113 at 14."""
import functools
import struct

from . import fonts

DPI = 384


def pixels(size_pt):
    """A printed size in whole pixels."""
    return max(1, round(size_pt * DPI / 72))


@functools.lru_cache(maxsize=64)
def _tables(path):
    """(units per em, usWinAscent, usWinDescent, {pixels: (ascent, descent)} of VDMX, {pixels: widths
    by glyph} of hdmx) of a TrueType file; None where it is not one."""
    with open(path, "rb") as f:
        b = f.read()
    if b[:4] not in (b"\0\1\0\0", b"true"):
        return None
    at = {}
    for i in range(struct.unpack_from(">H", b, 4)[0]):
        tag, _sum, start, _length = struct.unpack_from(">4sIII", b, 12 + 16 * i)
        at[tag] = start
    if b"head" not in at or b"OS/2" not in at:
        return None
    em = struct.unpack_from(">H", b, at[b"head"] + 18)[0]
    ascent, descent = struct.unpack_from(">HH", b, at[b"OS/2"] + 74)
    heights, widths = {}, {}
    if b"VDMX" in at:
        o = at[b"VDMX"]
        n = struct.unpack_from(">H", b, o + 4)[0]
        for k in range(n):  # the group for square pixels: the first whose ratio takes 1:1 in
            _set, x, y0, y1 = struct.unpack_from(">BBBB", b, o + 6 + 4 * k)
            if not (x or y0 or y1) or y0 <= x <= y1:
                g = o + struct.unpack_from(">H", b, o + 6 + 4 * n + 2 * k)[0]
                for r in range(struct.unpack_from(">H", b, g)[0]):
                    size, top, bottom = struct.unpack_from(">Hhh", b, g + 4 + 6 * r)
                    heights[size] = (top, -bottom)
                break
    if b"hdmx" in at:
        o = at[b"hdmx"]
        _version, n, length = struct.unpack_from(">HhI", b, o)
        for k in range(n):
            r = o + 8 + k * length
            widths[b[r]] = b[r + 2:r + length]
    return em, ascent, descent, heights, widths


def _file_tables(font):
    """(_tables of the font's file, whether that file is its own family's); (None, False) without one."""
    family, bold, italic = fonts.spec(font)
    path, used = fonts._find(family, bold, italic)
    try:
        return (_tables(str(path)) if path else None), (used or "").lower() == family.lower()
    except (OSError, struct.error):
        return None, False


@functools.cache
def line_height(font, size_pt):
    """(ascent, descent) in points of a line of `font` at a printed size; None where its own file is
    not here to say."""
    tables, own = _file_tables(font)
    if tables is None or not own:
        return None
    em, ascent, descent, heights, _widths = tables
    px = pixels(size_pt)
    up, down = heights.get(px) or (round(ascent * px / em), round(descent * px / em))
    return up * 72 / DPI, down * 72 / DPI


@functools.cache
def em_of_height(font, descent):
    """A font's size over its line's height (ascent and descent), of a line whose descent is `descent`
    of that height: the whole-pixel size whose rounded ascent and descent are in that ratio. None
    where none is, or the font's own file is not here. Imported drawings' texts keep such lines:
    Arial's 19 of 101 pixels is the font at 91. Its 19 of 100 is the font at 89 or 90: the smaller is
    taken, at which an MEP model's commonest texts have capitals of 1.5 and 5 mm to the hundredth."""
    tables, own = _file_tables(font)
    if tables is None or not own:
        return None
    em, up, down, _heights, _widths = tables
    for px in range(8, 400):
        high, low = round(up * px / em), round(down * px / em)
        if abs(low / (high + low) - descent) < 1e-5:
            return px / (high + low)
    return None


LAID_SLACK = 0.03  # points a line may run over its box: the box is kept in whole hundredths of a millimetre


@functools.cache
def exact(font):
    """Whether `font`'s lines are measured as Revit measured them: its own file is here, or a
    substitute's with the same advances (fonts.SUBSTITUTES, but Verdana's)."""
    family, bold, italic = fonts.spec(font)
    used = (fonts._find(family, bold, italic)[1] or "").lower()
    alike = () if family.lower() == "verdana" else fonts.SUBSTITUTES.get(family.lower(), ())
    return bool(used) and used in (family.lower(), *(s.lower() for s in alike))


@functools.cache
def _advance(font, px, ch):
    tables, own = _file_tables(font)
    widths = tables[4].get(px) if tables is not None and own else None
    if widths is not None:
        glyph = fonts.font_object(font).has_glyph(ord(ch))
        if glyph and glyph < len(widths):
            return widths[glyph]
    return round(fonts.text_length(ch, font, 1.0) * px)


def forget():
    """Drop what was read of fonts, as fonts.warn_substituted does between prints."""
    for fn in (line_height, em_of_height, exact, _advance):
        getattr(fn, "cache_clear", lambda: None)()


def width(text, font, size_pt):
    """A line's width in points, before any Width Factor."""
    px = pixels(size_pt)
    font = fonts.spec(font)
    return (sum(_advance(font, px, c) for c in text) + 1) * 72 / DPI if text else 0.0
