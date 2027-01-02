"""Schedules on sheets: element schedules as tables, revision schedules and sheet lists."""

from dataclasses import replace

from .. import pdf
from ..elements.schedules import REVISIONS
from ..model import pens
from . import state
from .primitives import PT
from .text import LINE_PITCH, NOTE_PITCH, put_text, text_len, true_len


# Schedule styles measured on Revit's print (TableCellStyle is not decoded): sizes in pt, rows in
# inches. Revision table: header 19 pt centred in a 0.384 in row, body 12.5 pt in 0.256 in rows,
# 0.037 in from the column's left. Sheet Index: title 19 pt bold, header 12.5 pt bold, body
# 12.5 pt in 0.2395 in rows.
ROW_PER_PT = 1.455  # a schedule row's height per point of its text's printed size (Trebuchet MS)
# ... by font, where it differs: Arial rows are lower (Snowdon's Sheet Index, 12.5 pt in 17.25 pt
# rows; M002's tables, 17.28 pt), Trebuchet MS's 1.455 (test02 9.5 pt in 13.84; Snowdon's
# revision header 19 pt in 27.6)
ROW_PER_PT_BY_FAMILY = {"arial": 1.38, "arial narrow": 1.375}  # Arial Narrow: 10 pt in 13.75 pt rows


# ... and by its type's own size (CellStyle.size_px, 1/96 in), which Revit's rows follow and not
# the size printed, rounded to the half point: Trebuchet MS of 18, 12 and 9 px in rows of 27.64,
# 18.425 (Snowdon's revision table, twenty a sheet) and 13.84 pt (test02's)
ROW_PER_PX_BY_FAMILY = {"trebuchet ms": 1.5355}


def row_pt(size, font, style=None):
    """The height (pt) of a row of text printed at `size` pt in `font`, of the CellStyle `style`
    where it is decoded."""
    per_px = ROW_PER_PX_BY_FAMILY.get(style.font.lower()) if style is not None and style.font else None
    return style.size_px * per_px if per_px else size * row_per_pt(font)


def row_per_pt(font):
    """ROW_PER_PT for a (family, bold, italic) font."""
    family = font[0] if isinstance(font, tuple) else str(font)
    return ROW_PER_PT_BY_FAMILY.get(family.lower(), ROW_PER_PT)


BORDER_STYLE = -2000042  # the line style schedule cells' borders name (TableCellStyle m_border*LineStyle)


SCHEDULE_STYLES = {
    "revision": dict(title=None, head=(19.0, ("Trebuchet MS", False, False), 0.3838),
                     body=(12.5, ("Trebuchet MS", False, False), 0.2559)),
    "list": dict(title=(19.0, ("Trebuchet MS", True, False), 0.37), head=(12.5, ("Trebuchet MS", True, False), 0.27),
                 body=(12.5, ("Arial", False, False), 0.2395)),
}


# element schedules (M002, measured): title row 0.42 in, header and body rows 0.24 in, all Arial
# 12.5 pt, text 0.04 in from the column's left; header and data cells carry their own 0.24 pt
# borders, blank and footer rows none
TABLE_STYLE = dict(title=(12.5, ("Arial", False, False), 0.42), row=(12.5, ("Arial", False, False), 0.24))


ALIGN = {0: "left", 1: "centre", 2: "right"}


def cell_font(style, fallback):
    """(size pt, font spec) of a decoded CellStyle, else the measured fallback."""
    if style is None:
        return fallback
    return style.size_pt, (style.font, style.bold, False)


# text's inset from a cell's side: 0.75 mm, 2.126 pt, in Revit's PDFs of a 39-sheet MEP model's
# cable schedules (3,645 left-aligned cells of 10 pt Arial Narrow, every one), where 0.04 in had
# set them 0.75 pt right
PAD_IN = 0.75 / 25.4
# a wrapped heading's lines are this many times its text's size apart (Arial Narrow 14 pt, 16.5
# pt): closer than rows; its row is one line's row and the rest at this pitch
LINE_PER_PT = 16.5 / 14


def wrap(text, font, size, width):
    """A cell's text in lines that fit its width, broken at spaces as Revit breaks a heading
    too long for its column; a word longer than the width keeps a line of its own."""
    lines = []
    for word in text.split():
        if lines and true_len(f"{lines[-1]} {word}", font, size) <= width:
            lines[-1] += f" {word}"
        else:
            lines.append(word)
    return lines or [""]


def draw_table(page, so):
    sc = so.schedule
    _s, _f, title_h = TABLE_STYLE["title"]
    _s, _f, row_h = TABLE_STYLE["row"]
    title_font = cell_font(sc.title_style, TABLE_STYLE["title"][:2])
    ncol = len(sc.columns)
    head = [(cell_font(c, TABLE_STYLE["row"][:2]), ALIGN.get(c.halign, "centre")) for c in sc.header_styles] or [(TABLE_STYLE["row"][:2], "centre")] * ncol
    bodyst = [(cell_font(c, TABLE_STYLE["row"][:2]), ALIGN.get(c.halign, "left")) for c in sc.body_styles] or [(TABLE_STYLE["row"][:2], "left")] * ncol
    # with decoded text types a row is its text's size times the font's ratio (row_per_pt), a
    # heading's row as many of its lines as the longest wraps to; else the measured heights
    line_in = lambda sf: sf[0] * row_per_pt(sf[1]) / 72
    if sc.body_styles:
        row_h = max(line_in(sf) for sf, _a in bodyst)
    if sc.title_style:
        title_h = max(title_h, line_in(title_font))
    H = page.rect.height
    x0, y = so.origin[0] * PT, H - so.origin[1] * PT
    xs = [x0]
    for _n, w in so.schedule.columns:
        xs.append(xs[-1] + w * PT)
    shape = page.new_shape()

    def text(cx, cw, top, h, t, sf, align):
        if t:
            size, font = sf
            w = text_len(t, font, size)
            tx = {"centre": cx + (cw - w) / 2, "left": cx + PAD_IN * 72, "right": cx + cw - PAD_IN * 72 - w}[align]
            put_text(page, (tx, top + h / 2 + 0.35 * size), t, fontname=font, fontsize=size)

    def cells(top, h):
        for a, b in zip(xs, xs[1:]):
            shape.draw_rect(pdf.Rect(a, top, b, top + h))

    if so.schedule.name and sc.show_title:
        shape.draw_rect(pdf.Rect(xs[0], y, xs[-1], y + title_h * 72))
        text(xs[0], xs[-1] - xs[0], y, title_h * 72, so.schedule.name, title_font, ALIGN.get(sc.title_style.halign if sc.title_style else 1, "centre"))
        y += title_h * 72
    h = row_h * 72
    heads = [wrap(name, sf[1], sf[0], b - a - 2 * PAD_IN * 72) if sc.header_styles else [name]
             for (name, _w), a, b, (sf, _al) in zip(so.schedule.columns, xs, xs[1:], head)]
    # headings sit at the row's foot, a one-line heading level with a two-line one's last line
    each = max(line_in(sf) for sf, _a in head) * 72 if sc.header_styles else h
    pitch = max(sf[0] for sf, _a in head) * LINE_PER_PT if sc.header_styles else h
    head_h = max(h, each + pitch * (max(len(t) for t in heads) - 1)) if heads else h
    cells(y, head_h)
    for t, a, b, (sf, al) in zip(heads, xs, xs[1:], head):
        for k, ln in enumerate(t):
            text(a, b - a, y + head_h - each - pitch * (len(t) - 1 - k), each, ln, sf, al)
    y += head_h
    for kind, row in so.table:
        style = [bodyst[i] if i < len(bodyst) else bodyst[-1] for i in range(len(row))]
        if kind != "row":
            # footers and totals start in the first column and run on, as Revit prints them
            for t, a, b, (sf, _al) in zip(row, xs, xs[1:], style):
                text(a, b - a, y, h, t, sf, "left")
            y += h
            continue
        # a cell's text too long for its column wraps, and its row grows to hold it
        texts = [wrap(t, sf[1], sf[0], b - a - 2 * PAD_IN * 72) if t and sc.body_styles and text_len(t, sf[1], sf[0]) > b - a - 2 * PAD_IN * 72 else [t]
                 for t, a, b, (sf, _al) in zip(row, xs, xs[1:], style)]
        pitch = max(sf[0] for sf, _a in style) * LINE_PER_PT
        rh = h + pitch * (max((len(t) for t in texts), default=1) - 1)
        cells(y, rh)
        for t, a, b, (sf, al) in zip(texts, xs, xs[1:], style):
            for k, ln in enumerate(t):
                text(a, b - a, y + pitch * k, h, ln, sf, al)
        y += rh
    # the cells' border line style (-2000042) gives the grid's pen; M002's measured 0.24 pt else
    shape.finish(color=(0, 0, 0), width=_style_width(sc.grid_style or BORDER_STYLE) or 0.24)
    shape.commit()


def _style_width(style):
    """The printed width (pt) of a line style's (a category's) annotation pen, or None."""
    if not state.PEN_PATH or style is None:
        return None
    pen = pens.category_pens(state.PEN_PATH).get(style, {}).get(pens.PROJECTION)
    return pens.annotation_width_pt(state.PEN_PATH, pen) if pen else None


# a self-sizing revision table's rows, measured in an MEP model's Revit prints (8 pt Verdana, 60 sheets):
# one of n lines is n lines and CELL_EXTRA points high (two: 20.49), its first baseline CELL_BASE x the
# size below its top; the empty row under its header is SPACER x the size (11.09)
CELL_EXTRA, CELL_BASE, SPACER = 0.99, 1.114, 1.386


def draw_rising(page, so):
    """A revision table as high as its rows, built upwards from its origin: its title, its
    header, an empty row (spacer), and its rows, the first lowest; a cell too long for its
    column wraps and its row grows to hold it. A line may run from its inset to the column's far
    side: in an MEP model's prints "JK /IH" is whole 1.6 points over the inset there (2.1 wide),
    and "EC /CK" breaks, 4.2 over."""
    from .annotate import _placer
    sc = so.schedule
    x0, y = so.origin[0] * PT, page.rect.height - so.origin[1] * PT
    xs = [x0]
    for _n, w in sc.columns:
        xs.append(xs[-1] + w * PT)
    shape = page.new_shape()
    pad = PAD_IN * 72

    def put(text, style, a, b, baseline):
        size, font = cell_font(style, None)
        w = true_len(text, font, size) * style.width_factor
        x = {"centre": (a + b - w) / 2, "left": a + pad, "right": b - pad - w}[ALIGN.get(style.halign, "left")]
        _placer(page, pdf.Point(x, baseline), 0.0, style.width_factor, size, (0, 0, 0))(x, baseline, text, font)

    def row(cells, styles, foot):
        """Draws a row standing on `foot`; the row's top."""
        lines, high = [], 0.0
        for text, style, a, b in zip(cells, styles, xs, xs[1:]):
            size, font = cell_font(style, None)
            pitch = NOTE_PITCH.get(font[0].lower(), LINE_PITCH) * size
            got = wrap(text, font, size, (b - a - pad) / style.width_factor)  # to the column's far side
            lines.append((got, pitch, size))
            high = max(high, len(got) * pitch + CELL_EXTRA)
        top = foot - high
        for (got, pitch, size), style, a, b in zip(lines, styles, xs, xs[1:]):
            for k, text in enumerate(got):
                if text:
                    put(text, style, a, b, top + CELL_BASE * size + k * pitch)
        for a, b in zip(xs, xs[1:]):
            shape.draw_rect(pdf.Rect(a, top, b, foot))
        return top

    foot = y
    if sc.title and sc.title_style:
        high = max((sc.title_height or 0.0) * PT, sc.title_style.size_pt * ROW_PER_PT)
        y -= high
        centred = replace(sc.title_style, halign=1)
        put(sc.title, centred, xs[0], xs[-1], y + high / 2 + 0.42 * centred.size_pt)
    if sc.show_headers:
        y = row([name for name, _w in sc.columns], sc.header_styles, y)
        if sc.spacer and so.rows:
            y -= SPACER * sc.body_styles[0].size_pt
    for cells in so.rows:
        y = row(cells, sc.body_styles, y)
    shape.draw_rect(pdf.Rect(x0, y, xs[-1], foot))
    shape.finish(color=(0, 0, 0), width=_style_width(sc.grid_style or BORDER_STYLE) or 0.51)
    shape.commit()


def draw_schedule(page, so):
    if so.table is not None:
        return draw_table(page, so)
    sc = so.schedule
    if sc.category == REVISIONS and not sc.top_down and not sc.fixed_height and sc.header_styles and sc.body_styles:
        return draw_rising(page, so)
    heads = [c[0] for c in so.schedule.columns]
    kind = "revision" if heads[:3] == ["No.", "Description", "Date"] else "list"
    st = SCHEDULE_STYLES[kind]
    H = page.rect.height
    x0, top = so.origin[0] * 12 * 72, H - so.origin[1] * 12 * 72
    widths = [w * 12 * 72 for _, w in so.schedule.columns]
    x1 = x0 + sum(widths)
    y = top
    shape = page.new_shape()

    def text_in(cell_x, cell_w, row_top, row_h, text, size, font, align):
        w = text_len(text, font, size)
        tx = {"centre": cell_x + (cell_w - w) / 2, "left": cell_x + 0.037 * 72, "right": cell_x + cell_w - 0.037 * 72 - w}[align]
        put_text(page, (tx, row_top + row_h / 2 + 0.35 * size), text, fontname=font, fontsize=size)

    sc = so.schedule
    ncol = len(widths)
    # fonts, sizes, bold and alignment from the file (Schedule.*_style); heights as measured
    head = [(*cell_font(c, st["head"][:2]), ALIGN.get(c.halign, "centre")) for c in sc.header_styles] or [(*st["head"][:2], "centre")] * ncol
    body = [(*cell_font(c, st["body"][:2]), ALIGN.get(c.halign, "left")) for c in sc.body_styles] or [(*st["body"][:2], "left")] * ncol
    if st["title"] and sc.show_title and so.schedule.name and not so.schedule.name.startswith("<"):
        size, font = cell_font(sc.title_style, st["title"][:2])
        h = st["title"][2]
        if sc.title_height:  # at least its stored height (feet), else the measured one
            h = max(sc.title_height * 12, ROW_PER_PT * size / 72)
        text_in(x0, x1 - x0, y, h * 72, so.schedule.name, size, font, ALIGN.get(sc.title_style.halign, "centre") if sc.title_style else "centre")
        y += h * 72
    # a row is as high as its text's size makes it (row_pt); the measured heights where no style is
    # decoded
    row_h = lambda styles, fallback: max(row_pt(*cell_font(c, None), c) for c in styles) if styles else fallback * 72
    hh = row_h(sc.header_styles, st["head"][2]) if sc.show_headers else 0.0
    bh = row_h(sc.body_styles, st["body"][2])
    xs = [x0]
    for w in widths:
        xs.append(xs[-1] + w)
    # a table built top down has its header then its rows, downwards from its origin; built
    # bottom up (a title block's revision table, m_bBuildScheduleTopDown false) its header
    # hangs below the origin and its rows stack upwards, the first lowest. A fixed-height table
    # shows empty rows to its height
    rows = list(so.rows)
    if so.schedule.fixed_height:
        room = so.schedule.fixed_height * 12 * 72 - (y - top) - hh
        while (len(rows) + 1) * bh <= room + 0.01:
            rows.append([""] * len(widths))
    down = sc.top_down
    head_top = y
    if hh:
        for (name, _), cx, cw, (size, font, al) in zip(so.schedule.columns, xs, widths, head):
            text_in(cx, cw, head_top, hh, name, size, font, al)
    first = y + hh if down else y
    step = bh if down else -bh
    for k, row in enumerate(rows):
        row_top = first + k * step if down else first + (k + 1) * step
        for text, cx, cw, (size, font, al) in zip(row, xs, widths, body):
            if text:
                text_in(cx, cw, row_top, bh, text, size, font, al)
    edges = [first + k * step for k in range(len(rows) + 1)]
    if hh:
        edges.append(head_top + hh if not down else head_top)
    lo, hi = min(edges), max(edges)
    for e in edges:
        if lo < e < hi:
            shape.draw_line(pdf.Point(x0, e), pdf.Point(x1, e))
    grid_top, top, y = lo, min(top, lo), hi
    end = y  # the last row's line (test02: Revit's grid stops there, short of the fixed height)
    for cx in xs[1:-1]:
        shape.draw_line(pdf.Point(cx, grid_top), pdf.Point(cx, end))
    # the cells' border line style (-2000042) gives the grid's annotation pen (test02 pen 2,
    # 1.42 pt, frame included; Snowdon pen 1); the measured widths where it is not known
    inner = _style_width(sc.grid_style or BORDER_STYLE)
    shape.finish(color=(0, 0, 0), width=inner or 0.24, closePath=False)
    shape.draw_rect(pdf.Rect(x0, top, x1, end))
    # the outline in its own line style where the schedule names one (Snowdon's Sheet Index: Wide
    # Lines, pen 5, 1.3 pt), else the grid's
    outline = _style_width(sc.outline_style) if sc.outline_style and sc.show_outline else None
    shape.finish(color=(0, 0, 0), width=outline or inner or 0.58)
    shape.commit()
