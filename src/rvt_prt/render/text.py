"""Fonts and text: embedded fonts, text widths, word wrap, notes' line metrics, text blocks hung
from a TextData anchor."""
import math
import re
from fractions import Fraction


from .. import pdf
from .primitives import PT


def font_alias(page, name):
    """Embed the font `name` (a (family, bold, italic) spec, or a base-14 name meaning Arial) in
    the page from its file (fonts.file_for), and return the name to draw with. Unembedded base-14 text is
    left out by some viewers; each font file is written once per document."""
    from ..model import fonts
    a = fonts.alias(name)
    if a not in pdf.page_font_names(page):
        path = fonts.file_for(fonts.spec(name))
        if path:
            pdf.embed_font(page, a, path=path)
        else:
            pdf.embed_font(page, a, buffer=pdf.builtin_font(fonts.builtin(name)).buffer)
    return a


def text_len(text, font, size):
    from ..model import fonts
    return fonts.text_length(text, font, size)


def true_len(text, font, size):
    """text_len in the font asked for, where another is drawn in its place (fonts.widening)."""
    from ..model import fonts
    return text_len(text, font, size) * fonts.widening(text, font)


def put_text(page, point, text, fontname="helv", **kw):
    """page.insert_text with an embedded font (one with the text's glyphs: fonts.covering)."""
    from ..model import fonts
    return pdf.insert_text(page, point, text, fontname=font_alias(page, fonts.covering(fontname, text)), **kw)


def scale_text(scale):
    """1/96 -> 1/8" = 1'-0"; 1.0 -> 1 : 1."""
    if not scale:
        return ""
    ratio = round(1 / scale)
    if ratio in (1, 2, 3, 4, 6, 12) or (ratio % 12 == 0 and ratio > 12):
        inch = Fraction(12, ratio)
        return f'{inch.numerator}/{inch.denominator}" = 1\'-0"' if inch.denominator != 1 else f'{inch.numerator}" = 1\'-0"'
    return f"1 : {ratio}"


LINE_PITCH = 1.137  # Revit's line spacing for a note, x the text size (Snowdon prints)


ASCENT = 0.905  # Arial ascent, x the text size


# Revit's printed Trebuchet MS note lines are 0.85% wider than the font's advance widths (median
# of 26 lines on M000); its Arial notes wrap as the plain widths do
WRAP_WIDTH_FACTOR = {"trebuchet ms": 1.0085}


# where a line may break besides a space: after a hyphen within a word, before a letter. All 42 lines
# Revit ends at one in two MEP models' prints go on with a letter ("E-00-680-" / "xx-010", "NON-" /
# "COMBUSTIBLE"), none with a digit
HYPHEN_BREAK = re.compile(r"(?<=\w-)(?=[^\W\d_])")


def one_style(lines):
    """The (bold, italic) all of a text's lines share, else regular. Arial's bold has lines of its own height
    (153 pixels at 25 pt, the regular's 149: as Autodesk's sample notes are stored)."""
    styles = {(bool(line[1]), bool(line[2])) for line in lines or () if line[0].strip()}
    mixed = len(styles) != 1 or any(len(line) > 5 and line[5] for line in lines or ())
    return (False, False) if mixed else next(iter(styles))


def line_metrics(family, size, style=(False, False)):
    """(line pitch, first baseline below the line's top) in points of a note's text: its font's own on
    Revit's layout grid (gdi.line_height), else, its file not here, as measured on prints."""
    from ..model import gdi
    own = gdi.line_height((family, *style), size)
    if own is not None:
        return sum(own), own[0]
    return NOTE_PITCH.get(family.lower(), LINE_PITCH) * size, NOTE_ASCENT.get(family.lower(), ASCENT) * size


def laid_len(text, font, size):
    """A line's width as Revit measures it to break it (gdi.width): the printed text's is true_len, as is
    this of a font whose file is not here (rounding Verdana's widths as measured lost 0.5% of an MEP model)."""
    from ..model import gdi
    return gdi.width(text, font, size) if gdi.exact(font) else true_len(text, font, size)


def set_len(pieces, size, width_factor, printed):
    """The width Revit centres or right-aligns a line of [(text, font)] by: as it laid it out, which the
    printed letters, `printed` points wide, run a little over or short of. So a centred label of an MEP
    model's Verdana starts 0.13, 0.18 or -0.21 points off its letters' centre, as half the difference is."""
    from ..model import gdi
    if not all(gdi.exact(f) for _t, f in pieces):
        return printed
    pixel = 72 / gdi.DPI  # each run's width counts the line's one more pixel
    return (sum(laid_len(t, f, size) for t, f in pieces if t) - pixel * (sum(1 for t, _f in pieces if t) - 1)) * width_factor


def _pieces(text, hyphens=True):
    """[(what joins it to the piece before, a space or nothing, piece)]: a text cut where its lines may
    break, at its spaces alone without `hyphens`."""
    return [(" " if k == 0 else "", piece) for word in text.split(" ")
            for k, piece in enumerate(HYPHEN_BREAK.split(word) if hyphens else (word,))]


def wrap(text, width_pt, size, font="helv", factor=1.0, lead=0.0, hyphens=True):
    """Greedy word wrap at `width_pt` (Helvetica, Arial's metrics, by default); explicit breaks kept,
    spaces at a line's end not measured.
    `lead`: points the first line starts in by (after a list item's tab); the rest start at 0.
    `hyphens`: whether a line may break after one (_pieces)."""
    lines = []
    for para in text.split("\n"):
        line = None  # not "": a line keeps the spaces it starts with (a title block's " 1 : 100")
        for join, word in _pieces(para, hyphens):
            trial = word if line is None else line + join + word
            # spaces at the end of a line hang past the box, as Revit's do (a schematic's note of two
            # lines, its first ending in a space 0.4 pt over its box, had printed a blank line between)
            if line and word and laid_len(trial.rstrip(" "), font, size) * factor > width_pt - (lead if not lines else 0.0):
                lines.append(line)
                line = word
            else:
                line = trial
        lines.append(line or "")
    return lines


def wrap_runs(pieces, width_pt, size, factor=1.0, lead=0.0):
    """wrap() of a line in runs of their own fonts ([(text, font)]): [[(text, font)]] per line,
    broken between words as wrap breaks them, each run keeping its font; `lead` as wrap's."""
    words = []  # [(join, [(text, font)])]: a word may span runs ("Origin" bold, "." regular)
    for text, font in pieces:
        for k, (join, part) in enumerate(_pieces(text)):
            if k > 0 or not words:  # a space or a hyphen: the next word begins
                words.append((join, []))
            if part:
                words[-1][1].append((part, font))
    lines, line = [], []

    def length(ws):
        runs = _joined(ws)
        return sum(laid_len(t, f, size) for t, f in runs)

    for word in words:
        trial = line + [word]
        if line and word[1] and length(trial) * factor > width_pt - (lead if not lines else 0.0):
            lines.append(_joined(line))
            line = [word]
        else:
            line = trial
    lines.append(_joined(line))
    return lines


def _joined(words):
    """Words ([(join, [(text, font)])]) as one line's runs, each after what joins it to the word before,
    runs of one font merged."""
    out = []
    for k, (join, word) in enumerate(words):
        if k > 0 and out:  # the space between words, in the font of the run before it
            out[-1] = (out[-1][0] + join, out[-1][1])
        for t, f in word:
            if out and out[-1][1] == f:
                out[-1] = (out[-1][0] + t, f)
            else:
                out.append((t, f))
    return out


# line pitch / size, measured on the print: Verdana 12.2 pt for 10 pt notes (235 lines of a 156 MB MEP
# model's level 03 plan); Arial Narrow 1.181 to 1.182 (2,026 pairs of lines in a 39-sheet MEP model's
# prints, its schematics' legends)
# a note's first baseline below its top, x its size, by font: Arial's ascent (ASCENT, M101's notes);
# Trebuchet MS's notes sat 0.07 x their size high at it (M000: 1.8 pt at 25 pt, 0.6 at 9.5); Verdana's
# 0.092 (0.104 low at 1.101 by 10, 13.5 and 27.5 pt alike, 1,096 lines of an MEP model's prints); Arial Narrow's 0.062
# (0.62 pt at 10 pt, 4,305 lines of a 39-sheet MEP model's notes; 1.8 pt at 39.5, 0.2 at 7)
NOTE_ASCENT = {"arial narrow": 0.96, "trebuchet ms": 0.975, "verdana": 0.997}
NOTE_PITCH = {"arial": 1.137, "arial narrow": 1.181, "trebuchet ms": 1.265, "verdana": 1.219}


# points a title block's line may run over its box: in two MEP models' Revit prints Arial Narrow's 0.38 over
# are whole, Verdana's 0.57 over is whole ("Scale (@ A0):")
TB_SLACK = {"verdana": 0.6}
TB_PITCH = 1.267  # Snowdon title block: 12.5 pt Trebuchet lines 0.22 in apart
# ... x the text type's own size (Font.m_size), where known: the printed size is rounded to the
# half point and the pitch is not (Snowdon's M001, 9 pt type printed 12.5: 15.84 pt apart, 1.760;
# M000, 13.5 pt type printed 19: 23.81 pt apart, 1.764, where 1.267 x 19 put the third line 1.5 pt low)
TB_PITCH_NOMINAL = 1.763


TB_ASCENT, TB_DESCENT = 0.905, 0.212
# a title block line's baseline below the top of its line, x the text size: measured on the
# baselines of Revit's PDFs (Snowdon's M001, 19 lines of 9.5 to 63 pt, and test02's A101), where
# TB_ASCENT put every line 0.08 of its size too high
TB_BASELINE = 0.985


# Families whose title-block lines TB_PITCH_NOMINAL spaces, as measured: Revit's Trebuchet MS lines
# lie 15.84 pt apart where their boxes give 15.75 (Snowdon's M001). Other families take their box's
# line height (box_pitch): a 39-sheet MEP model's Arial Narrow at 2.5 mm prints 11.81 pt apart and
# its boxes give 11.81 to 11.82, at 5 mm 22.69 and 22.68, where the rule gave 12.49 and 24.98.
BOX_PITCH_RULED = {"trebuchet ms"}


def box_pitch(box_pt, n, pitch):
    """A text's line pitch: its box's height over its `n` printed lines, Revit's box being sized to
    them; a label's (`n` None), whose value differs from sheet to sheet, over the lines `pitch`
    fits in its box (90.77 pt: four of 22.69). `pitch` where that is not near it (lines wrapped
    otherwise than Revit's)."""
    if n is None:
        n = max(1, round(box_pt / pitch))
    got = box_pt / n if n else 0.0
    return got if 0.8 * pitch <= got <= 1.2 * pitch else pitch


def tab_stop(x, tab):
    """The first multiple of `tab` past `x` (points from the box's left): where a tab moves to."""
    return (math.floor(x / tab + 1e-9) + 1) * tab


def _after_tabs(runs, n):
    """The [(text, bold, italic)] runs of a line after its first `n` tabs."""
    out = []
    for t, b, i in runs:
        while n and "\t" in t:
            t = t.split("\t", 1)[1]
            n -= 1
        if not n:
            out.append((t, b, i))
    return out


def tb_font(bold, italic, family="Trebuchet MS"):
    return (family, bool(bold), bool(italic))


# An underline's depth under the baseline and its thickness, regular and bold, x the text's size:
# measured on 14 Verdana notes of an MEP model's prints, 9 and 12 pt (each font may have its own)
UNDERLINE_DROP, UNDERLINE_PT, UNDERLINE_BOLD_PT = 0.098, 0.066, 0.105


def draw_underline(page, at, length, size, bold, colour=(0, 0, 0)):
    """A text's underline, `length` points long from its start: at(along, down) is the page point
    so far along the text and down from its baseline."""
    line = [(p.x, p.y) for p in (at(0.0, UNDERLINE_DROP * size), at(length, UNDERLINE_DROP * size))]
    pdf.stroke_raw(page, pdf.polyline_ops(page, [line], colour, size * (UNDERLINE_BOLD_PT if bold else UNDERLINE_PT)))


def draw_text_block(page, origin, width_ft, flags, lines, size, family="Trebuchet MS", base=(1.0, 0.0), nominal=None,
                    width_factor=1.0, tab=None, box_height=None, label=False):
    """Lines hung from a TextData anchor (m_flags: 0x40/0x80/0x100 left/centre/right,
    0x200/0x400/0x800 top/middle/bottom), each aligned like the anchor. A line may carry its runs
    of mixed style (titleblock.rtf_lines), drawn each in its own font where the line is not
    wrapped. `base` is the direction the text runs in on the sheet (y up): the block is laid out
    as if it ran left to right, then turned about its anchor. `nominal`: the text type's size in
    points, which spaces the lines (TB_PITCH_NOMINAL). `width_factor`: the text type's, which every
    width and the text itself are squeezed by. `tab`: the text type's Tab Size in points, where a
    left-aligned line's tab moves on to (tab_stop); elsewhere a tab is a space. `box_height`: a
    text's box in points, which Revit sizes to its printed lines, or a `label`'s to the lines its
    family's sample value took (box_pitch)."""
    from ..model import fonts
    wf = width_factor
    H = page.rect.height
    width = width_ft * PT
    h = "centre" if flags & 0x80 else "right" if flags & 0x100 else "left"
    v = "middle" if flags & 0x400 else "bottom" if flags & 0x800 else "top"
    pitch = TB_PITCH_NOMINAL * nominal if nominal else TB_PITCH * size
    from ..model import gdi
    laid = gdi.line_height((family, *one_style(lines)), size)  # its own font's on Revit's grid
    slack = gdi.LAID_SLACK if gdi.exact((family, False, False)) else TB_SLACK.get(family.lower(), 0.5)
    if laid is not None:
        pitch = sum(laid)
    # a text's box no higher than its lines unbroken: Revit broke none of them (a 39-sheet MEP
    # model's "Sheet Number", 0.54 over its box's width and one line high, is whole on all 38 sheets)
    # (the font's measured pitch, not the rule's: over its cover's 13 lines the two are a line apart)
    whole = bool(box_height) and not label and box_height < (len(lines) + 0.5) * line_metrics(family, size, one_style(lines))[0]
    wrapped = []  # (text, bold, italic, runs or None, [(text, font, x)] before a tab, x of the text, underlined)
    for text, bold, italic, *rest in lines:
        runs = rest[2] if len(rest) > 2 else None
        under = len(rest) > 3 and rest[3]
        pre, lead = [], 0.0
        if "\t" in text and tab and h == "left" and width > 0:  # a list item: its number, then its text at a tab stop
            font = tb_font(bold, italic, family)
            *heads, text = text.split("\t")
            for head in heads:
                pre.append((head, font, lead))
                lead = tab_stop(lead + true_len(head, font, size) * wf, tab)
            if runs:
                runs = _after_tabs(runs, len(heads))
        elif "\t" in text:
            text = text.replace("\t", " ")
            runs = [(t.replace("\t", " "), b, i) for t, b, i in runs] if runs else None
        if runs and text and width > 0 and not whole:  # words of mixed style, wrapped across their runs
            for k, part in enumerate(wrap_runs([(t, tb_font(b, i, family)) for t, b, i in runs if t], width + slack, size, wf, lead)):
                wrapped.append(("".join(t for t, _f in part), bold, italic, part, pre if k == 0 else [], lead if k == 0 else 0.0, under))
            continue
        parts = wrap(text, width + slack, size, tb_font(bold, italic, family), wf, lead) if text and width > 0 and not whole else [text]
        for k, part in enumerate(parts):
            wrapped.append((part, bold, italic, [(t, tb_font(b, i, family)) for t, b, i in runs] if runs and len(parts) == 1 else None,
                            pre if k == 0 else [], lead if k == 0 else 0.0, under))
    lines = wrapped
    if laid is None and box_height and family.lower() not in BOX_PITCH_RULED:
        pitch = box_pitch(box_height, None if label else len(lines), pitch)
    height = len(lines) * pitch
    x, y = origin[0] * PT, H - origin[1] * PT
    left = x - {"left": 0, "centre": width / 2, "right": width}[h]
    top = {"top": y, "middle": y - height / 2, "bottom": y - height + (0.0 if laid is not None else (TB_PITCH - 1 - TB_DESCENT) * size)}[v]
    base_y = top + (laid[0] if laid is not None else TB_BASELINE * size)
    ux, uy = base[0], -base[1]  # the text's direction on the page (y down)
    turned = abs(ux - 1.0) > 1e-6 or abs(uy) > 1e-6
    angle = math.degrees(math.atan2(-uy, ux))  # counter-clockwise

    def at_page(lx, at_y):
        dx, dy = lx - x, at_y - y  # along the text, and down from it, from the anchor
        return pdf.Point(x + dx * ux - dy * uy, y + dx * uy + dy * ux)

    def put(lx, at_y, text, font):
        wide = wf * fonts.widening(text, font)  # as wide as in the font asked for
        squeeze = pdf.Matrix(wide, 0, 0, 1, 0, 0)
        if not turned:
            if wide == 1.0:
                put_text(page, (lx, at_y), text, fontsize=size, fontname=font)
            else:
                put_text(page, (lx, at_y), text, fontsize=size, fontname=font, morph=(pdf.Point(lx, at_y), squeeze))
            return
        pt = at_page(lx, at_y)
        quarter = round(angle / 90) * 90
        if wide != 1.0:  # squeezed along the text, then turned
            put_text(page, pt, text, fontsize=size, fontname=font, morph=(pt, squeeze * pdf.Matrix(angle)))
        elif abs(angle - quarter) < 1e-6:
            put_text(page, pt, text, fontsize=size, fontname=font, rotate=quarter % 360)
        else:
            put_text(page, pt, text, fontsize=size, fontname=font, morph=(pt, pdf.Matrix(angle)))

    for text, bold, italic, runs, pre, lead, under in lines:
        font = tb_font(bold, italic, family)
        for t, f, at in pre:
            if t:
                put(left + at, base_y, t, f)
        if text:
            pieces = runs or [(text, font)]
            w = sum(true_len(t, f, size) for t, f in pieces) * wf
            laid_w = set_len(pieces, size, wf, w)
            lx = {"left": left + lead, "centre": x - laid_w / 2, "right": x - laid_w}[h]
            if under:
                draw_underline(page, lambda along, down, lx=lx, y0=base_y: at_page(lx + along, y0 + down), w, size, bold)
            for t, f in pieces:
                put(lx, base_y, t, f)
                lx += true_len(t, f, size) * wf
        base_y += pitch
