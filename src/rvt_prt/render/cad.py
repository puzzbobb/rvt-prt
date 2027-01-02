"""Draws imported and linked CAD files (geometry.imports) in the views that show them."""
import math

import numpy as np

from .. import pdf
from ..model import fonts, gdi, pens, strokefont
from . import layers, state
from .linework import LINK_PROJ_PT, _draw_lines, _Segs, halftone
from .primitives import PT, owner
from .text import put_text, text_len

THIN_PT = 0.03  # how far a thinned polyline may lie from its points: half a pixel's width at 1200 dpi
MIN_TEXT_PT = 0.1  # smaller is not drawn: no print could show it


def shown(v, imports):
    """The Imports a viewport's view shows: its own, and in a plan the model's in its range, but
    what it hides by category, workset or one by one. In range is what reaches above its bottom and
    starts below its top, or lies whole on its bottom: measured on 13 plans of an MEP model with
    Revit's prints. A flat drawing on level 2 shows in level 2's plans, whose bottom that is, not in
    level 1's, whose top it is; a survey reaching up to level 0 from below shows in the plan that
    looks lower, not in level 0's."""
    from ..core import partitions
    hidden = state.HIDDEN.get(v.view_id, frozenset())
    out = []
    for i in imports:
        if i.view is None:
            if v.drafting or not v.view_range:
                continue
            bottom, _col, _cut, depth, top = v.view_range
            low = min(bottom, depth)
            if i.low > top - 1e-6 or i.high < low + 1e-6 and i.low < low - 1e-6:
                continue
            if v.worksets and state.PEN_PATH and partitions.elements(state.PEN_PATH).get(i.element_id) in v.worksets:
                continue
        elif i.view != owner(v):
            continue
        if i.category not in hidden and i.element_id not in v.hidden_elements:
            out.append(i)
    return out


def draw_imports(page, v, imports):
    """The view's CAD files, clipped to its crop: fills, then lines, then text, each in the pen,
    colour and line pattern of its CAD layer or its own."""
    if not (imports and v.view_basis and v.view_origin and v.crop and v.scale and state.PEN_PATH):
        return 0
    source, n = state.PEN_PATH, 0
    hidden = state.HIDDEN.get(v.view_id, frozenset())
    axes = np.array([v.view_basis[0][:2], v.view_basis[1][:2]], dtype=float).T
    origin = np.asarray(v.view_origin, dtype=float)[:2]
    colours, widths, dashes = pens.style_colours(source), pens.style_pens(source), pens.style_dashes(source)
    layer_of = pens.style_categories(source)

    def off(style):
        return layer_of.get(style, (None,))[0] in hidden  # a CAD layer the view hides

    for i in shown(v, imports):
        def ink(style, pale=i.category in v.halftones):
            colour = colours.get(style, (0.0, 0.0, 0.0))
            return halftone(colour) if pale else colour

        with layers.of(page, layers.IMPORTS):
            n += _fills(page, v, [([(r - origin) @ axes for r in rings], ink(s))
                                  for rings, s in i.fills if not off(s)])
        segs, styles = _segments(i, origin, axes, v.crop, THIN_PT / (v.scale * PT))
        order = np.argsort(styles, kind="stable")
        ids, first = np.unique(styles[order], return_index=True)
        lines = []
        for style, at in zip(ids.tolist(), np.split(order, first[1:])):
            if off(style):
                continue
            width = pens.model_width_pt(source, widths[style], v.scale) if style in widths else None
            lines.append((_Segs(segs[at], np.zeros(len(at), np.int64), [(i.element_id, layers.IMPORTS, layers.IMPORTED)]),
                          width or LINK_PROJ_PT, ink(style), dashes.get(style), ""))
        n += _draw_lines(page, v, lines)
        with layers.of(page, layers.IMPORTS):
            for t in i.texts:
                if not off(t.style):
                    n += _text(page, v, t, (np.asarray(t.point) - origin) @ axes, np.asarray(t.base) @ axes, ink(t.style))
    return n


def _segments(i, origin, axes, crop, tolerance):
    """((n, 2, 2) view feet, (n,) styles) of an Import's polylines that reach the crop, each
    thinned to `tolerance`: arcs and splines are read finer than a plan's scale can show (an MEP
    model's CAD floor plan, 1.4 million segments, made a page of 64 MB)."""
    import shapely
    if not len(i.counts):
        return np.zeros((0, 2, 2)), np.zeros(0, np.int64)
    points = (i.points - origin) @ axes
    start = np.cumsum(i.counts) - i.counts
    lo, hi = np.minimum.reduceat(points, start), np.maximum.reduceat(points, start)
    near = (hi[:, 0] >= crop[0]) & (lo[:, 0] <= crop[2]) & (hi[:, 1] >= crop[1]) & (lo[:, 1] <= crop[3])
    line = np.repeat(np.arange(len(near)), i.counts)
    points, line = points[near[line]], line[near[line]]
    if not len(points):
        return np.zeros((0, 2, 2)), np.zeros(0, np.int64)
    ids, line = np.unique(line, return_inverse=True)
    lines = shapely.simplify(shapely.linestrings(points, indices=line), tolerance, preserve_topology=False)
    points, line = shapely.get_coordinates(lines, return_index=True)
    same = line[1:] == line[:-1]
    return np.stack([points[:-1], points[1:]], axis=1)[same], i.styles[ids][line[1:][same]]


def _fills(page, v, fills):
    import shapely
    H, n = page.rect.height, 0
    x0, y0, x1, y1 = v.crop
    crop = shapely.box(x0, y0, x1, y1)
    shape = page.new_shape()
    for rings, colour in fills:
        lo, hi = np.min([r.min(axis=0) for r in rings], axis=0), np.max([r.max(axis=0) for r in rings], axis=0)
        if hi[0] < x0 or lo[0] > x1 or hi[1] < y0 or lo[1] > y1:
            continue
        if lo[0] < x0 or hi[0] > x1 or lo[1] < y0 or hi[1] > y1:
            area = shapely.Polygon()
            for r in rings:
                area = area.symmetric_difference(shapely.make_valid(shapely.Polygon(r)))
            area = area.intersection(crop)
            rings = [np.asarray(ring.coords) for p in getattr(area, "geoms", [area]) if p.geom_type == "Polygon" and not p.is_empty
                     for ring in (p.exterior, *p.interiors)]
        for r in rings:
            shape.draw_polyline([pdf.Point((v.offset[0] + v.scale * x) * PT, H - (v.offset[1] + v.scale * y) * PT) for x, y in r])
        if rings:
            shape.finish(color=None, fill=colour, width=0, even_odd=True)
            n += 1
    shape.commit()
    return n


# a text's stored width is not its letters' advances but within 2% of them (4,699 Arial texts of an MEP model);
# the drawing's own width factors lie far from 1 (0.83), and a text without one Revit prints unsqueezed
NO_SQUEEZE = 0.03


def _text(page, v, t, at, base, colour):
    """A text's lines, each as wide as Revit's where the font is not at hand (m_width), hung from
    its point by its alignment. The crop cuts it as it cuts lines, and a letter wholly outside is
    left out: of an MEP model's survey levels across a plan's edge, "27.24" prints as its "4" and
    "20.86" without its CL, whichever side their points lie (sixty in Revit's print)."""
    k = v.scale * PT
    if t.height * k < MIN_TEXT_PT:
        return 0
    x0, y0, x1, y1 = v.crop
    reach = max(t.width, t.height) + t.total  # no letter lies farther from the point
    if not (x0 - reach <= at[0] <= x1 + reach and y0 - reach <= at[1] <= y1 + reach):
        return 0
    inside = x0 + reach <= at[0] <= x1 - reach and y0 + reach <= at[1] <= y1 - reach
    font = fonts.font_object(t.font)
    em = gdi.em_of_height(t.font, t.descent / t.height)
    size = round(t.height * k * em * 2) / 2 if em else t.height * k / (font.ascender - font.descender)
    # the baseline, down a line: Simplex's stored descent (4 / 22) is not where Revit sets it
    down = t.height * font.ascender / (font.ascender - font.descender) if t.font[0].lower() in strokefont.NAMES else t.height - t.descent
    widest = max(text_len(s, t.font, size) for s in t.lines)
    squeeze = t.width * k / widest if widest > 0 and t.width > 0 else 1.0
    if em and abs(squeeze - 1) < NO_SQUEEZE:
        squeeze = 1.0
    pitch = t.total * k / len(t.lines)  # a line and the font's external leading under it (Arial's 3 pixels of 103)
    tall = t.total * k
    top = {0: 0.0, 8: -tall}.get(t.align & 24, -tall / 2)  # down the text from its point
    x, y = (v.offset[0] + v.scale * at[0]) * PT, page.rect.height - (v.offset[1] + v.scale * at[1]) * PT
    c, s = base[0], -base[1]  # on the page, y down
    turn = pdf.Matrix(squeeze, 0, 0, 1, 0, 0) * pdf.Matrix(math.degrees(math.atan2(base[1], base[0])))
    on_sheet = [(v.offset[n % 2] + v.scale * e) * PT for n, e in enumerate(v.crop)]  # y up
    cut, drawn = False, 0
    if not inside:
        import shapely
        crop = shapely.box(on_sheet[0], page.rect.height - on_sheet[3], on_sheet[2], page.rect.height - on_sheet[1])
    for row, line in enumerate(t.lines):
        if not line.strip():
            continue
        long = text_len(line, t.font, size) * squeeze
        dx = {0: 0.0, 2: -long}.get(t.align & 6, -long / 2)
        dy = top + down * k + row * pitch
        if not inside:
            ends = [text_len(line[:n], t.font, size) * squeeze for n in range(len(line) + 1)]
            high = top + row * pitch
            cells = [shapely.Polygon([(x + a * c - b * s, y + a * s + b * c) for a, b in (
                (dx + e0, high), (dx + e1, high), (dx + e1, high + t.height * k), (dx + e0, high + t.height * k))])
                for e0, e1 in zip(ends, ends[1:])]
            kept = [n for n, cell in enumerate(cells) if cell.intersects(crop)]
            if not kept or not line[kept[0]:kept[-1] + 1].strip():
                continue
            line, dx = line[kept[0]:kept[-1] + 1], dx + ends[kept[0]]
            if not cut and not all(crop.covers(cells[n]) for n in kept):
                cut = True
                pdf.stroke_raw(page, "q %.3f %.3f %.3f %.3f re W n\n" % (
                    on_sheet[0], on_sheet[1], on_sheet[2] - on_sheet[0], on_sheet[3] - on_sheet[1]))
        point = pdf.Point(x + dx * c - dy * s, y + dx * s + dy * c)
        put_text(page, point, line, fontsize=size, fontname=t.font, color=colour, morph=(point, turn))
        drawn = 1
    if cut:
        pdf.stroke_raw(page, "Q\n")
    return drawn

