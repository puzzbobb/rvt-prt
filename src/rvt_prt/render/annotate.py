"""Annotations in a viewport: datums, grids, text notes, tags, detail curves, filled regions, room
tags, and annotation family instances on the sheet."""
import dataclasses
import math

import numpy as np

from .. import pdf
from ..model import fonts, pens
from . import state
from .primitives import PT, dash_spans, draw_leader, in_crop, owner, stroke_segments, to_sheet
from .text import LINE_PITCH, TB_ASCENT, TB_DESCENT, WRAP_WIDTH_FACTOR, draw_underline, laid_len, line_metrics, one_style, put_text, set_len, tab_stop, tb_font, text_len, true_len, wrap, wrap_runs

LEVELS = -2000240  # OST_Levels
TITLE_BLOCKS = -2000280
SECTIONS = -2000200  # the category view filters on section marks name ("Doc Section" filters, a 156 MB MEP model)


def draw_datums(page, viewports):
    """Elevation markers and section lines in plans, level lines in sections and elevations
    (datums.py), at annotation pen 1 (test02's print; their categories' pens not decoded)."""
    if state.PEN_PATH is None:
        return
    H = page.rect.height
    P = lambda p: pdf.Point(p[0] * PT, H - p[1] * PT)
    shape = page.new_shape()
    n = 0
    for v in viewports:
        marks = datum_marks(v)
        _elevation_marks(page, v, [(data, view) for kind, data, view in marks if kind == "arrow"])
        for kind, data, _view in marks:
            if kind == "arrow":
                continue
            if kind == "circle":
                (c, r) = data
                shape.draw_circle(P(c), r * PT)
            else:
                shape.draw_line(P(data[0]), P(data[1]))
            n += 1
    if n:
        shape.finish(color=(0, 0, 0), width=pens.annotation_width_pt(state.PEN_PATH, 1) or 0.5, closePath=False)
        shape.commit()


# an elevation mark's labels: its view's reference label (none of a mark of its own view's), name,
# sheet number and detail number on it
MARK_NAME, MARK_SHEET, MARK_DETAIL = -1005112, -1006601, -1006602
ELEVATION_MARKS = -2006045  # OST_ElevationMarkSymbols, whose style lines By Category are in


def _elevation_marks(page, v, arrows):
    """The markers of `arrows` (datums.plan_marks' "arrow"s, their views) as their family draws
    them: its body where the marker stands, turned with its first arrow, and a pointer along each
    arrow shown, their labels naming the view and its sheet, kept to be read from below or right."""
    if not arrows:
        return
    from ..elements import families
    marks, drawn = families.elevation_marks(str(state.PEN_PATH)), set()
    styles = pens.style_categories(state.PEN_PATH)
    default = next((s for s, (c, kind) in styles.items() if c == ELEVATION_MARKS and kind == pens.PROJECTION), None)

    def draw(part, at, ex, ey, view):
        name, (number, detail) = names.get(view, ""), state.VIEW_SHEETS.get(view, ("", ""))
        said = {MARK_NAME: name, MARK_SHEET: number, MARK_DETAIL: detail}
        curves = []
        for c in part[0]:
            c2 = families.Styled(c)
            c2.style, c2.fill, c2.rings = default if c.style is None else c.style, c.fill, c.rings
            curves.append(c2)
        on = lambda p: (p[0] * ex[0] + p[1] * ey[0], p[0] * ex[1] + p[1] * ey[1], 0.0)
        texts = [said_ for t, params in part[1] if (said_ := _mark_label(t, params, said, on)) is not None]
        _draw_family(page, lambda p: (at[0] + p[0], at[1] + p[1]), [_moved(c, on) for c in curves], texts)
    for (c, _q, marker, arrow, axes), view in arrows:
        body, pointers = marks[marker]
        names = {view: pointers[arrow][2]}
        if marker not in drawn:
            drawn.add(marker)
            (_x, (dx, dy)) = axes
            draw(body, c, (dy, -dx), (dx, dy), view)
        draw(pointers[arrow][3], c, *axes, view)


def _moved(c, on):
    """A family's curve (families.Styled) with its points, and its region's rings, through `on`."""
    from ..elements.families import Styled
    out = Styled([on(p) for p in c])
    out.style, out.fill, out.rings = c.style, c.fill, [[on(p) for p in ring] for ring in c.rings]
    return out


def _mark_label(t, params, said, on):
    """A mark's label (a FamilyText) saying `said` of its parameters ({parameter: text}), set through
    `on` and turned to be read from below or from the right; None where it has nothing to say."""
    lines = []
    for param, new_line in params:
        if said.get(param):
            if lines and not new_line:
                lines[-1] += " " + said[param]
            else:
                lines.append(said[param])
    if params and not lines:
        return None
    (bx, by, _), (ux, uy, _) = on(t.base), on(t.up)
    n = math.hypot(bx, by) or 1.0
    bx, by, flags = bx / n, by / n, t.flags
    across = {0x40: 0x100, 0x100: 0x40}
    down = {0x200: 0x800, 0x800: 0x200}
    swap = lambda flags, pairs: (flags & ~sum(pairs)) | sum(b for a, b in pairs.items() if flags & a)
    if bx * uy - by * ux < 0:  # mirrored: its letters are not
        flags = swap(flags, down)
    if not -89.9 < math.degrees(math.atan2(by, bx)) <= 90.1:
        bx, by, flags = -bx, -by, swap(swap(flags, down), across)
    return dataclasses.replace(t, origin=on(t.origin), base=(bx, by, 0.0), up=(-by, bx, 0.0), flags=flags, align=None,
                               lines=[(line, *t.lines[0][1:]) for line in lines] if params else t.lines)


def datum_marks(v):
    """[(kind, data, view id)] in sheet feet that draw_datums draws for a viewport: datums.plan_marks
    in a plan (a mark's view id the elevation's or section's view), datums.section_levels in a
    section or elevation (no view); [] for others or where its records do not read."""
    from ..elements import datums, families
    from ..geometry import sections
    if state.PEN_PATH is None:
        return []
    try:
        if sections.is_section(v):
            if LEVELS in state.HIDDEN.get(v.view_id, ()):
                return []  # Golden Nugget's sections and elevations all hide their 100 levels
            return [("line", seg, None) for seg in datums.section_levels(v, state.PEN_PATH)]
        if not v.view_range:
            return []
        if SECTIONS in state.HIDDEN.get(v.view_id, ()):
            hides = lambda params: True  # noqa: E731
        else:
            shut = [f for f in state.HIDDEN_FILTERS.get(v.view_id, ()) if SECTIONS in f.categories]
            hides = lambda params, shut=shut: any(f.matches(SECTIONS, None, params) for f in shut)  # noqa: E731
        placed = state.PLACED_VIEWS
        return datums.plan_marks(v, state.PEN_PATH, hides, (lambda vid: vid in placed) if placed is not None else lambda vid: True,
                                 families.elevation_marks(str(state.PEN_PATH)))
    except (KeyError, ValueError, IndexError, TypeError):
        return []


def _ink(v, category):
    """Black, or its halftone where the view draws the category so."""
    from .linework import halftone
    return halftone((0.0, 0.0, 0.0)) if category in v.halftones else (0, 0, 0)


GRIDS, ROOM_TAGS = -2000220, -2000480  # OST_Grids, OST_RoomTags (a space tag's is its family's: TagStyle)


# how far past a view's crop its grids run, in points: on two MEP models' prints (740 lines, 1:96 and 1:100)
# whatever the type's end segment (70.9 and 72 pt) and the view's annotation crop offsets (72 to 230 pt, on or
# off). An inch and 0.56: what the 0.56 is is not known
PAST_CROP = 72.56


def draw_grids(page, viewports, grids):
    """Grids on a sheet's plan viewports (see grids.py). A viewport draws the part of each grid
    within its crop grown by PAST_CROP; the parts that aligned viewports
    (same placement) draw are joined into one line, with the head at its bubble end."""
    from shapely.geometry import LineString, Point, box as sbox
    from ..elements import grids as G
    H = page.rect.height
    runs = {}  # (grid, placement) -> [t0, t1, viewport, unit, a, grid, type]
    for v in viewports:
        if not (grids and v.crop and v.view_basis and v.view_origin and v.view_id in state.PLAN_VIEWS):
            continue
        (bx, by, _bz), o = v.view_basis, v.view_origin
        view = lambda p, bx=bx, by=by, o=o: ((p[0] - o[0]) * bx[0] + (p[1] - o[1]) * bx[1], (p[0] - o[0]) * by[0] + (p[1] - o[1]) * by[1])
        crop = sbox(*v.crop)
        place = (round(v.offset[0], 6), round(v.offset[1], 6), round(v.scale, 9), tuple(round(c, 6) for c in o[:2]), tuple(map(tuple, (bx, by))))
        for g in grids:
            if g.element_id in v.hidden_elements:
                continue
            gt = state.GRID_TYPES.get(g.type_id) or G.GridType(0.0, None)
            m = PAST_CROP / PT / v.scale  # model feet
            start, end = (g.in_views or {}).get(v.view_id, (g.start, g.end))  # the view's own ends, if it moves them
            dx, dy = end[0] - start[0], end[1] - start[1]
            L = math.hypot(dx, dy)
            if L < 1e-6:
                continue
            u = (dx / L, dy / L)
            past = gt.end_length / v.scale if g.boxed else 0.0  # a scope box's grid runs on past its ends
            a = (start[0] - past * u[0], start[1] - past * u[1])  # the bubble end
            line = LineString([view(a), view((end[0] + past * u[0], end[1] + past * u[1]))])
            if not line.intersects(crop):
                continue
            x0, y0, x1, y1 = v.crop
            part = line.intersection(sbox(x0 - m, y0 - m, x1 + m, y1 + m))
            if part.is_empty or part.geom_type != "LineString":
                continue
            ts = sorted(line.project(Point(c)) for c in part.coords)
            key = (g.element_id, place)
            if key in runs:
                runs[key][0] = min(runs[key][0], ts[0])
                runs[key][1] = max(runs[key][1], ts[-1])
            else:
                runs[key] = [ts[0], ts[-1], v, u, a, g, gt]
    n = 0
    for t0, t1, v, u, a, g, gt in runs.values():
        sheet = lambda p: pdf.Point(to_sheet(v, (p[0], p[1], 0))[0] * PT, H - to_sheet(v, (p[0], p[1], 0))[1] * PT)
        at = lambda t: (a[0] + t * u[0], a[1] + t * u[1])
        r = gt.head_half[0] if gt.head_half else 0.0  # paper feet
        centre = sheet(at(t0 - r / v.scale))
        # as a Shape's draw_line, draw_polyline and finish wrote them (pdf.polyline_ops)
        ink = _ink(v, GRIDS)
        width, head_width = ((pens.annotation_width_pt(state.PEN_PATH, pen) if state.PEN_PATH else None) or 0.24
                             for pen in (gt.pen, gt.head_pen))
        p, q = sheet(at(t0)), sheet(at(t1))
        # the end dashes and, from the gap after the first, the rest in the pattern: a DXF or DWFx,
        # which has no patterns, keeps an unbroken line, as Revit's DXF has it
        spans = dash_spans(math.hypot(q.x - p.x, q.y - p.y), gt.dashes) if gt.dashes else []
        if len(spans) > 1:
            f = spans[0][1] / spans[-1][1]
            c, d = ((p.x + k * (q.x - p.x), p.y + k * (q.y - p.y)) for k in (f, 1 - f))
            ops = pdf.polyline_ops(page, [[(p.x, p.y), c], [d, (q.x, q.y)]], ink, width)
            ops += pdf.polyline_ops(page, [[c, d]], ink, width, dashes=f"[{' '.join(f'{v:g}' for v in gt.dashes)}] {gt.dashes[0]:g}")
        else:
            ops = pdf.polyline_ops(page, [[(p.x, p.y), (q.x, q.y)]], ink, width)
        if gt.head_curves:
            ops += pdf.polyline_ops(page, [[(centre.x + x * PT, centre.y - y * PT) for x, y, *_z in pts] for pts in gt.head_curves],
                                    ink, head_width, fill=(1, 1, 1))
        pdf.stroke_raw(page, ops)
        if not gt.head_curves and r:
            shape = page.new_shape()
            shape.draw_circle(centre, r * PT)
            shape.finish(color=ink, fill=(1, 1, 1), width=head_width)
            shape.commit()
        if gt.size_ft:
            from ..elements import annotations
            from ..model import gdi
            font = (gt.font, gt.bold, gt.italic)
            size = annotations.points(gt.size_ft, gt.font)
            w = set_len([(g.name, font)], size, gt.width_factor, text_len(g.name, font, size) * gt.width_factor)
            high, ascent = line_metrics(gt.font, size, font[1:]) if gdi.line_height(font, size) else ((TB_ASCENT + TB_DESCENT) * size, TB_ASCENT * size)
            x = centre.x + gt.label_at[0] * PT - (w / 2 if gt.label_flags & 0x80 else w if gt.label_flags & 0x100 else 0.0)
            y = centre.y - gt.label_at[1] * PT + ascent - (high / 2 if gt.label_flags & 0x400 else high if gt.label_flags & 0x800 else 0.0)
            _placer(page, pdf.Point(x, y), 0.0, gt.width_factor, size, ink)(x, y, g.name, font)
        n += 1
    return n


NOTE_SLACK = 1.4  # points a line may run over its note's box and print whole, at any size, where its font isn't in
# NOTE_SLACKS: Revit prints whole lines up to 1.3 pt over (two of 25 pt on Snowdon's M000; five bold Verdana
# ones of 10 pt in an MEP model, 0.9 to 1.2) and wraps those 2.4 over at 10 pt and 3.1 at 117
NOTE_SLACKS = {  # {(font, bold): points}, halfway from the last line printed whole to the first broken
    # a 39-sheet MEP model's: 0.544 over whole and 0.553 broken at 10 pt (355 and 162 lines), 0.31 and 0.88 at 7
    ("arial narrow", False): 0.548,
}
BREAK_SLACK = 0.055  # points a line broken from a longer paragraph may run over its box, x its size, its font's
# NOTE_SLACKS at most: at 1.4 pt a word more stayed on a line of 22 of the MEP model's sheets than Revit prints there
BREAK_SLACKS = {  # {(font, bold): x its size}, where measured
    ("verdana", False): 0.01,  # of 542 broken lines of 10 pt in an MEP model those kept run to the box, the next word 0.17 over
}


def _slack(font, size):
    """(points a whole line, points a line of a broken paragraph) may run over the box, in `font`
    (family, bold, italic): none where it is measured as Revit measured it (gdi.exact), else as
    the prints show of a font not installed."""
    from ..model import gdi
    if gdi.exact(font):
        return gdi.LAID_SLACK, gdi.LAID_SLACK
    key = (font[0].lower(), bool(font[1]))
    whole = NOTE_SLACKS.get(key, NOTE_SLACK)
    return whole, min(BREAK_SLACKS.get(key, BREAK_SLACK) * size, whole)


def _placer(page, origin, angle, width_factor, size, colour):
    """put(x, y, text, font, underline=0) for a note's text: at a point of the page as if the note
    were level, turned with it by `angle` (radians, counter-clockwise) about `origin`, squeezed to
    `width_factor`, and underlined over `underline` points of its line."""
    c, s = math.cos(angle), math.sin(angle)
    turn = pdf.Matrix(math.degrees(angle)) if angle else None

    def at(x, y):
        dx, dy = x - origin.x, y - origin.y
        return pdf.Point(origin.x + dx * c + dy * s, origin.y - dx * s + dy * c) if angle else pdf.Point(x, y)

    def put(x, y, text, font, underline=0.0):
        point, wide = at(x, y), width_factor * fonts.widening(text, font)  # as wide as in the font asked for
        morph = pdf.Matrix(wide, 0, 0, 1, 0, 0) * turn if turn else pdf.Matrix(wide, 0, 0, 1, 0, 0)
        put_text(page, point, text, fontsize=size, fontname=font, color=colour,
                 **({"morph": (point, morph)} if angle or wide != 1.0 else {}))
        if underline:
            draw_underline(page, lambda along, down: at(x + along, y + down), underline, size, font[1], colour)
    return put


def _turned_box(page, origin, angle, box, **finish):
    """A rectangle (x0, y0, x1, y1) of a note laid out level, turned with it about `origin` (_placer)."""
    c, s = math.cos(angle), math.sin(angle)
    at = lambda x, y: pdf.Point(origin.x + (x - origin.x) * c + (y - origin.y) * s, origin.y - (x - origin.x) * s + (y - origin.y) * c)
    x0, y0, x1, y1 = box
    shape = page.new_shape()
    shape.draw_polyline([at(x0, y0), at(x1, y0), at(x1, y1), at(x0, y1)])
    shape.finish(closePath=True, **finish)
    shape.commit()


def draw_notes(page, v, notes):
    """Text notes owned by the viewport's view, hung from m_orig, wrapped at their width
    but where Revit is told not to (TextNote.whole: a legend's "Typical Emergency Luminaire" runs
    past its box, and its ten labels below would be a line too low), in the RTF's font with its
    bold, italic and indented lines, in their type's colour."""
    if not (v.view_basis and v.view_origin and v.crop):
        return 0
    H = page.rect.height
    n = 0
    from ..model import gdi
    for t in notes:
        if t.owner_view != owner(v) or t.element_id in v.hidden_elements:
            continue
        if not in_crop(v, t.origin) and not any(in_crop(v, pt) for leader in (t.leaders or []) for pt in leader):
            continue
        x, y = to_sheet(v, t.origin)
        width = (t.width_ft or 1.0) * PT
        room = math.inf if getattr(t, "whole", False) else width  # its lines break past it
        size = t.size_pt
        wf = t.width_factor  # its type's Width Factor: every width below x it
        colour = t.colour or (0, 0, 0)  # its type's Color
        # the way it reads in the view: the note is laid out level, and each piece turned about its origin
        along = [sum(a * b for a, b in zip(t.base, axis)) for axis in v.view_basis[:2]]
        angle = math.atan2(along[1], along[0]) if math.hypot(*along) > 1e-6 else 0.0
        put = _placer(page, pdf.Point(x * PT, H - y * PT), angle if abs(angle) > 1e-4 else 0.0, wf, size, colour)
        src = t.lines if t.lines else [(line, False, False, 0, 0) for line in t.text.split("\n")]
        written = len(src)
        while src and not src[-1][0].strip():
            src = src[:-1]
        empty = written - len(src)  # lines left empty at its end count in its height, as in its m_height
        lines = []  # (text, font, indent pt, hanging prefix, runs [(text, font)] or None, underlined, start past the indent pt)
        for text, bold, italic, indent, *rest in src:
            first = rest[0] if rest else 0
            runs = rest[1] if len(rest) > 1 else None
            under = len(rest) > 2 and rest[2]
            font = (t.family, bold, italic)
            ind = indent / 20.0 * wf  # the indents squeezed with the text (a list's items 3.9 pt right of Revit's at 0.8)
            prefix = None
            if "\t" in text:  # a list item: the number hangs at indent + first-line indent
                prefix, text = text.split("\t", 1)
                if runs:  # the number is the first run's, up to the tab
                    head = next(k for k, r in enumerate(runs) if "\t" in r[0])
                    runs = [(r[0].split("\t", 1)[1], *r[1:]) if k == head else r for k, r in enumerate(runs) if k >= head]
            # a tab moves on to the text's indent where its line hangs before it, else to the next
            # tab stop: "-", tab, text on a line broken inside a list's item, that starts at the
            # item's indent and whose next lines go back to it (an MEP model's mechanical notes)
            lead = 0.0  # the text's start past the indent
            spare = 0.0  # what its first line may take more, in points
            if prefix is not None:  # empty where the line begins with its tab (a notes' sub-list)
                end = ind + first / 20.0 * wf + true_len(prefix, font, size) * wf
                if first >= 0:
                    lead = tab_stop(end, gdi.tab_pt(t.tab) * wf) - ind
                    # the pixel a line is wider than its letters is not counted after a stop: so of the one such
                    # item near its box (an MEP model's legend, 1,604 pixels in 1,604.3, whole), and against none
                    # of the 74 lists whose stored heights say how many lines Revit gave them
                    spare = 72 / gdi.DPI * wf if gdi.exact(font) else 0.0
                else:  # a number too wide for its indent ("10."): the text a space after it
                    lead = max(0.0, end + true_len(" ", font, size) * wf - ind)
            whole_slack, slack = _slack(font, size)
            if runs:  # words of mixed style: each run in its own font (titleblock.rtf_lines)
                pieces = [(rt, (t.family, rb, ri)) for rt, rb, ri in runs if rt]
                if pieces:  # the line's own style is its number's: the text's fonts decide
                    whole_slack, slack = (min(x) for x in zip(*(_slack(f, size) for _rt, f in pieces), strict=True))
                spaces = len(pieces[-1][0]) - len(pieces[-1][0].rstrip(" ")) if pieces else 0  # at a line's end they hang past the box
                over = true_len(" " * spaces, pieces[-1][1], size) if spaces else 0.0
                fits = lead - spare + (sum(laid_len(rt, f, size) for rt, f in pieces) - over) * wf <= room - ind + whole_slack
                factor = wf * (1.0 if fits or whole_slack == slack else WRAP_WIDTH_FACTOR.get(t.family.lower(), 1.0))
                for k, part in enumerate(wrap_runs(pieces, room - ind + (whole_slack if fits else slack), size, factor, lead - spare)):
                    lines.append(("".join(rt for rt, _f in part), font, ind,
                                  (prefix, ind + first / 20.0 * wf) if k == 0 and prefix else None, part, under, lead if k == 0 else 0.0))
                continue
            fits = lead - spare + laid_len(text.rstrip(" "), font, size) * wf <= room - ind + whole_slack  # a box fitted to its text
            factor = wf * (1.0 if fits or whole_slack == slack else WRAP_WIDTH_FACTOR.get(t.family.lower(), 1.0))
            for k, part in enumerate(wrap(text, room - ind + (whole_slack if fits else slack), size, font, factor, lead - spare) if text else [""]):
                lines.append((part, font, ind, (prefix, ind + first / 20.0 * wf) if k == 0 and prefix else None, None, under, lead if k == 0 else 0.0))
        h_anchor, v_anchor = t.anchor()
        pitch, ascent = line_metrics(t.family, size, one_style(t.lines))
        left = x * PT - {"left": 0, "centre": width / 2, "right": width}[h_anchor]
        height = (len(lines) + empty) * pitch
        top = H - y * PT - {"top": 0, "middle": height / 2, "bottom": height}[v_anchor]
        baseline = top + ascent
        ends = []  # each printed line's left and right, page points
        origin = pdf.Point(x * PT, H - y * PT)
        if t.border:
            off, pen_pt = t.border
            _turned_box(page, origin, angle, (left - off, top - off, left + width + off, top + height + off), color=colour, width=pen_pt)
        for line, font, ind, hang, part, under, lead in lines:
            if hang:
                put(left + hang[1], baseline, hang[0], font)
            if line:
                pieces = part or [(line, font)]
                w = sum(true_len(rt, f, size) for rt, f in pieces) * wf
                laid = set_len(pieces, size, wf, w)
                lx = left + ind + {"left": lead, "centre": max(0.0, (width - ind - laid) / 2), "right": max(0.0, width - ind - laid)}[t.align or h_anchor]
                ends.append((lx, lx + w))
                if t.opaque:
                    _turned_box(page, origin, angle, (lx, top, lx + w, top + pitch), color=None, fill=(1, 1, 1), width=0)
                for rt, f in pieces:
                    put(lx, baseline, rt, f, true_len(rt, f, size) * wf if under else 0.0)
                    lx += true_len(rt, f, size) * wf
            baseline += pitch
            top += pitch
        # a leader starts at the text, not at the box: its stored anchor is on the box's side,
        # which can lie well beyond a short line (Revit draws "LIFT STEELWORK" leader from the
        # word's end, its box twice as wide)
        lo, hi = (min(a for a, _b in ends), max(b for _a, b in ends)) if ends else (None, None)
        for end, elbow, anchor in t.leaders or []:
            ax, ay = to_sheet(v, anchor)
            px = ax * PT
            if angle or t.border:
                pass  # from its stored anchor, on the box's side
            elif hi is not None and px > hi + LEADER_GAP_PT:
                px = hi + LEADER_GAP_PT
            elif lo is not None and px < lo - LEADER_GAP_PT:
                px = lo - LEADER_GAP_PT
            draw_leader(page, v, [anchor, elbow, end], start=(px, H - ay * PT))
        n += 1
    return n


LEADER_GAP_PT = 1.0  # between a note's text and its leader (measured: about 1 pt)


def details_by_view(regions, curves, items):
    """draw_details' `regions`, `curves` and family instances `items` by the view owning each, in
    their order, and the curves by id (the regions' boundaries, draw_regions): every sheet is
    handed the model's all, and each of its views went through them (a 60-sheet MEP model's
    2,412 regions, 14,260 lines and 7,937 instances, each sheet: 6.3 s of its drawing)."""
    by_view = ({}, {}, {})
    for r in regions or []:
        by_view[0].setdefault(r.owner_view, []).append(r)
    for c in curves or []:
        by_view[1].setdefault(c.owner_view, []).append(c)
    for item in items or []:
        by_view[2].setdefault(item[0], []).append(item)
    return (*by_view, {c.element_id: c for c in curves or []})


def _affine(m):
    """p -> (m @ (p, 1))[:3], a family instance's transform, in plain floats: through numpy, one
    point at a time (np.r_), it was 17 s of a 39-sheet MEP model's 121 s profiled print."""
    (a0, a1, a2, a3), (b0, b1, b2, b3), (c0, c1, c2, c3) = (tuple(float(x) for x in row) for row in m[:3])
    return lambda p: (a0 * p[0] + a1 * p[1] + a2 * p[2] + a3, b0 * p[0] + b1 * p[1] + b2 * p[2] + b3,
                      c0 * p[0] + c1 * p[1] + c2 * p[2] + c3)


def draw_details(page, sheet, regions, curves, items, grouped=None):
    """Each view's detail elements in the order Revit draws them (views.draw_order: back to front,
    those its list leaves out after, by id): filled regions (draw_regions), detail lines
    (draw_curves; a region's boundary with its region) and annotation and detail family instances
    (families.sheet_annotations), so that a family's masking regions hide what lies under it and
    no more: a breaker symbol's mask cuts the cable it sits on at its contacts, and the cables a
    view brings in front of an earth bar's box still run into it (a 39-sheet MEP model). Each run
    of one kind is drawn together.

    A family instance is drawn from its family document: those the sheet's own view owns, and
    those of each placed view whose origin lies in its crop. The family's curves and text notes go
    through the instance transform: on the sheet, family and sheet units are both paper feet; in a
    view, the transform carries the view's scale (x100 at 1:100), which the viewport takes off
    again. A text hangs from its origin by its anchor flags (0x40/0x80/0x100 left, centre, right;
    0x200/0x400/0x800 top, middle, bottom), turned by its base vector.

    `grouped`: details_by_view of `regions`, `curves` and `items`, made once for all the sheets."""
    import itertools
    from ..model import filters, views
    if grouped is None:
        grouped = details_by_view(regions, curves, items)
    by_view_regions, by_view_curves, by_view_items, by_id = grouped
    instances = {}  # {place of the viewport, None the sheet's own: [(instance id, place, curves, texts, its filters' Look)]}
    shown = [(None, None, sheet.view_id)] + [(k, v, owner(v)) for k, v in enumerate(sheet.viewports)
                                             if v.view_basis and v.view_origin and v.view_id != sheet.view_id]
    for k, v, view in shown:
        for _owner, m, fc, texts, category, iid in by_view_items.get(view, ()):
            if category == TITLE_BLOCKS:  # title blocks are drawn by draw_titleblock
                continue
            a = _affine(m)  # once placed: a sheet is handed every view's instances
            look = None
            if v is None:
                place = lambda p, a=a: a(p)[:2]
            else:
                if v.crop and not in_crop(v, m[:3, 3]):
                    continue
                place = lambda p, a=a, v=v: to_sheet(v, a(p))
                # the view's filters: an MEP model's schematics colour their pipes, symbols placed along lines, so
                known = state.SYMBOL_VALUES.get(iid)
                if any(f.matches(category, None, known) for f in state.HIDDEN_FILTERS.get(v.view_id, ())):
                    continue
                look = filters.look(state.FILTER_LOOKS.get(v.view_id, ()), category, None, known)
            instances.setdefault(k, []).append((iid, place, fc, texts, look))
    n = 0
    for at, v in [*enumerate(sheet.viewports)] + ([(None, sheet.as_viewport())] if sheet.view_id else []):
        order = getattr(v, "draw_order", None) or {}
        entries, boundary = [], {}
        for r in by_view_regions.get(owner(v), ()):
            if r.element_id in v.hidden_elements:
                continue
            k = views.detail_rank(order, r.element_id, 0)
            entries.append((k, 0, "region", r))
            boundary.update(dict.fromkeys(r.curve_ids, k))
        for c in by_view_curves.get(owner(v), ()):
            if c.element_id in v.hidden_elements:
                continue
            entries.append((boundary.get(c.element_id) or views.detail_rank(order, c.element_id, 1), 1, "curve", c))
        for iid, place, fc, texts, look in instances.get(at, []):
            if iid in v.hidden_elements:
                continue
            entries.append((views.detail_rank(order, iid, 2), 2, "family", (place, fc, texts, look)))
        entries.sort(key=lambda e: (e[0], e[1]))
        done = 0
        for kind, run in itertools.groupby(entries, key=lambda e: e[2]):
            got = [e[3] for e in run]
            done += len(got)
            if kind == "region":
                n += draw_regions(page, v, got, by_id)
            elif kind == "curve":
                n += draw_curves(page, v, got, [e[3][:2] for e in entries[done:] if e[2] == "family"])
            else:
                for place, fc, texts, look in got:
                    n += _draw_family(page, place, fc, texts, look.halftone if look else False, look)
    return n


def draw_titleblock_fills(page, sheet):
    """The solid regions of the sheet's title block (a logo drawn in its family), under its lines;
    in its family's coordinates, as its lines are (titleblock.TitleBlock)."""
    grouped = state.DETAILS_BY_VIEW[1][2].get(sheet.view_id, ()) if state.DETAILS_BY_VIEW else \
        [a for a in state.SHEET_ANNOTATIONS if a[0] == sheet.view_id]
    fills = [c for _owner, _m, curves, _texts, category, _i in grouped if category == TITLE_BLOCKS
             for c in curves if getattr(c, "fill", None) is not None]
    return _draw_family(page, lambda p: p[:2], fills, []) if fills and sheet.view_id else 0


def _draw_family(page, place, curves, texts, pale=False, look=None):
    """A family's curves and texts, `place` taking its points (family feet) to sheet feet; each
    curve in its line style's colour, annotation pen and pattern where it carries one
    (families.Styled), else black at 0.24 pt; its masks and solid regions filled under them; each
    text in its type's colour; all in halftone where `pale`; `look`: its lines'
    colour, pen and pattern, and its regions' solid fill, by a view's filters (filters.Look)."""
    from .linework import halftone
    H = page.rect.height
    n = 0
    shade = halftone if pale else (lambda colour: colour)
    path = state.PEN_PATH
    colours = pens.style_colours(path) if path else {}
    weights = pens.style_pens(path) if path else {}
    dashes = pens.style_dashes(path) if path else {}
    groups = {}
    painted = look.fill if look else None  # a filter's solid surface pattern paints a mask too: a
    # cable symbol's 1 mm gap either side prints as a red bar in an MEP model's schematic
    for pts in curves:  # its masks and solid regions, under its own lines and over what was drawn
        # before it, each region's rings even-odd, as raw operators: a Shape per family was 2.5 s
        # of a 39-sheet MEP model's 39 sheets
        if getattr(pts, "fill", None) is not None:
            rings = [[(x * PT, H - y * PT) for x, y in (place(p) for p in r)] for r in pts.rings]
            pdf.stroke_raw(page, pdf.polyline_ops(page, rings, None, width=0, fill=painted or pts.fill, close=True, even_odd=True))
    for pts in curves:
        if getattr(pts, "fill", None) is not None:
            continue
        style = getattr(pts, "style", None)
        pen = look and look.pen or weights.get(style)
        key = (shade(look and look.line or colours.get(style, (0, 0, 0))), (pens.annotation_width_pt(path, pen) if pen else None) or 0.24,
               pens.line_patterns(path).get(look.pattern) if look and look.pattern else dashes.get(style))
        w = [place(p) for p in pts]
        x, y = [q[0] * PT for q in w], [q[1] * PT for q in w]
        x0, x1, y0, y1 = groups.setdefault(key, ([], [], [], []))  # segment ends, in lists: two
        x0 += x[:-1]  # np.stacks a curve were 1.1 s of a 39-sheet MEP model's 5,177 families
        x1 += x[1:]
        y0 += y[:-1]
        y1 += y[1:]
    for (colour, width, dash), (x0, x1, y0, y1) in groups.items():
        stroke_segments(page, np.array([x0, x1], float).T, np.array([y0, y1], float).T, colour, width, dashes=dash)
    for t in texts:
        o = place(t.origin)
        tip = place(tuple(np.add(t.origin, t.base)))
        ang = math.degrees(math.atan2(tip[1] - o[1], tip[0] - o[0]))
        h_anchor = "centre" if t.flags & 0x80 else "right" if t.flags & 0x100 else "left"
        v_anchor = "middle" if t.flags & 0x400 else "bottom" if t.flags & 0x800 else "top"
        align = t.align
        head = place(tuple(np.add(t.origin, t.up)))
        if (tip[0] - o[0]) * (head[1] - o[1]) < (tip[1] - o[1]) * (head[0] - o[0]):
            # in a mirrored symbol the text's place is mirrored and its letters are not: it reads
            # on from the other end, or hangs from its other edge (the room names of an MEP
            # model's drainage schematic, mirrored, had printed upside down)
            if -90.1 < ang <= 89.9:
                v_anchor = {"top": "bottom", "bottom": "top"}.get(v_anchor, v_anchor)
            else:
                ang += 180
                swap = {"left": "right", "right": "left"}
                h_anchor, align = swap.get(h_anchor, h_anchor), swap.get(align, align)
        if t.readable and not -89.9 < (ang + 180) % 360 - 180 < 90.1:
            # turned about its box, to read along the sheet or up it: Snowdon's "REF." of a refrigerator
            # facing down a plan
            ang += 180
            swap = {"left": "right", "right": "left", "top": "bottom", "bottom": "top"}
            h_anchor, v_anchor, align = swap.get(h_anchor, h_anchor), swap.get(v_anchor, v_anchor), swap.get(align, align)
        size = t.size_pt
        pitch, ascent = line_metrics(t.family, size, one_style(t.lines))
        src = [ln for ln in t.lines]
        while src and not src[-1][0].strip():
            src = src[:-1]
        empty = len(t.lines) - len(src)  # counted in its height (draw_notes)
        if t.width_ft:  # wrapped at its box, as a note is
            box = t.width_ft * PT
            broken = []
            for ln in src:
                font = (t.family, ln[1], ln[2])
                over, slack = _slack(font, size)
                fits = laid_len(ln[0].rstrip(" "), font, size) * t.width_factor <= box + over
                # a label breaks at spaces alone: an elevation mark's code of four hyphens stays whole in a
                # box a third its width, on 18 sheets (the one such label seen; notes do break there)
                broken += [(part, *ln[1:]) for part in ([ln[0]] if fits else wrap(ln[0], box + slack, size, font, t.width_factor, hyphens=t.param is None))]
            src = broken
        height = (len(src) + empty) * pitch
        top = {"top": 0, "middle": -height / 2, "bottom": -height}[v_anchor]
        c, s_ = math.cos(math.radians(ang)), math.sin(math.radians(ang))
        turn = lambda lx, ly: pdf.Point(o[0] * PT + lx * c + ly * s_, H - o[1] * PT - lx * s_ + ly * c)
        if t.boxed and src:
            # a boxed note: white-filled border, the width of its widest line, 1.257 x size a line
            widest = max(text_len(text, f, size) * fonts.widening(text, f) for text, bold, italic, *_r in src
                         for f in ((t.family, bold, italic),)) * t.width_factor
            left = {"left": 0, "centre": -widest / 2, "right": -widest}[align or h_anchor]
            bh = len(src) * 1.257 * size
            btop = {"top": 0, "middle": -bh / 2, "bottom": -bh}[v_anchor]
            shape = page.new_shape()
            shape.draw_polyline([turn(left, btop), turn(left + widest, btop), turn(left + widest, btop + bh), turn(left, btop + bh)])
            shape.finish(color=shade((0, 0, 0)), fill=(1, 1, 1), width=0.24, closePath=True)
            shape.commit()
        for k, (text, bold, italic, *_r) in enumerate(src):
            font = (t.family, bold, italic)
            wide = t.width_factor * fonts.widening(text, font)
            w = text_len(text, font, size) * wide
            laid = set_len([(text, font)], size, t.width_factor, w)
            lx = {"left": 0, "centre": -laid / 2, "right": -laid}[align or h_anchor]
            if t.width_ft and t.param is None:  # a text's word wider than its box starts at the box's left (a meter's "M",
                # its box 0.3 mm); a label's stays about its anchor (an elevation mark's code)
                lx = max(lx, {"left": 0, "centre": -box / 2, "right": -box}[align or h_anchor])
            ly = top + ascent + k * pitch  # local, y down
            pt = turn(lx, ly)
            colour = shade(getattr(t, "colour", None) or (0, 0, 0))
            put_text(page, pt, text, fontsize=size, fontname=font, color=colour,
                     morph=(pt, pdf.Matrix(wide, 0, 0, 1, 0, 0) * pdf.Matrix(ang)))
            if len(_r) > 3 and _r[3]:
                draw_underline(page, lambda along, down, lx=lx, ly=ly: turn(lx + along, ly + down), w, size, bold, colour)
        n += 1
    return n


TAG_SIZE_PT = 9.5


ARIAL_LINE = 1.144  # a tag label's box height / its text size (0.151 in for 9.5 pt)


def draw_family_texts(page, head, angle, symbol, values):
    """A tag family's fixed texts and labels, at their offsets (paper feet) from the head,
    turned by `angle` (0 or 90 degrees counter-clockwise). Anchors by m_flags; labels are filled
    from `values` ({BuiltInParameter: text}); a label with no value is left out."""
    H = page.rect.height
    hx, hy = head[0] * PT, H - head[1] * PT
    ca, sa = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    to_page = lambda x, y: (hx + x * ca - y * sa, hy - (x * sa + y * ca))
    items = [(t, t.lines, t.size_pt) for t in symbol.texts]
    for l in symbol.labels:
        value = values.get(l.param)
        if value:
            items.append((l, [(value, False, False)], l.height * 12 * 72 / ARIAL_LINE))
    family = getattr(symbol, "family", "Arial")
    n = 0
    for t, lines, size in items:
        lines = [x for x in lines if x[0]]
        if not lines:
            continue
        flags = t.flags
        h = "centre" if flags & 0x80 else "right" if flags & 0x100 else "left"
        vv = "middle" if flags & 0x400 else "bottom" if flags & 0x800 else "top"
        ox, oy = t.origin[0] * PT, t.origin[1] * PT  # local, y up
        pitch, ascent = line_metrics(getattr(t, "family", family), size, one_style(lines))
        height = len(lines) * pitch
        top = {"top": oy, "middle": oy + height / 2, "bottom": oy + height}[vv]
        base = top - ascent
        for text, bold, italic, *_ in lines:
            font = tb_font(bold, italic, getattr(t, "family", family))
            w = text_len(text, font, size)
            w = set_len([(text, font)], size, 1.0, w)
            lx = {"left": ox, "centre": ox - w / 2, "right": ox - w}[h]
            put_text(page, to_page(lx, base), text, fontname=font, fontsize=size, rotate=angle)
            base -= pitch
        n += 1
    return n


def _upright(v, t, axes):
    """Whether a tag reads bottom-to-top: along a duct that runs up the sheet more than across it."""
    line = t.axis or axes.get(t.tagged)
    if line is None:
        return False
    (bx, by, _bz) = v.view_basis
    (x0, y0), (x1, y1) = (p[:2] for p in getattr(line, "coords", line)[:2])
    return abs((x1 - x0) * by[0] + (y1 - y0) * by[1]) > abs((x1 - x0) * bx[0] + (y1 - y0) * bx[1])


LEADER_PT = 0.24  # Snowdon's tag leaders
HEAVY_END, HEAVY_PT = 7, 2.52  # LeaderStyle.m_tickType of "Heavy End 1/8"", its bar's width there


def _label_box(v, t, axes):
    """(x0, y0, x1, y1) of a tag's label about its head, points, y down, which its leader starts
    from: a line's box 1.144 of its size (5.1 pt over and under Snowdon's 9.5 pt labels), hung from
    each text's own origin and anchors where the tag type's family draws it. None without a text."""
    if t.graphics:
        from ..elements.titleblock import label_lines
        boxes = [_text_box(ft, lines) for ft, parts in t.graphics[1] if parts and (lines := label_lines(parts, (t.values or {}).get))]
        return (*np.min(boxes, axis=0)[:2], *np.max(boxes, axis=0)[2:]) if boxes else None
    w, h = text_len(t.text, "helv", TAG_SIZE_PT) / 2, TAG_SIZE_PT * ARIAL_LINE / 2
    if _upright(v, t, axes):
        w, h = h, w
    return -w, -h, w, h


def _text_box(t, lines):
    """(x0, y0, x1, y1) of a level family text's `lines` about the family's origin, points, y down (_draw_family)."""
    font = (t.family, False, False)
    w = max(text_len(line, font, t.size_pt) * fonts.widening(line, font) for line in lines) * t.width_factor
    h = len(lines) * line_metrics(t.family, t.size_pt, one_style(t.lines))[0]
    anchor = "centre" if t.flags & 0x80 else "right" if t.flags & 0x100 else "left"
    x = t.origin[0] * PT + {"left": 0, "centre": -w / 2, "right": -w}[t.align or anchor]
    y = -t.origin[1] * PT + (-h / 2 if t.flags & 0x400 else -h if t.flags & 0x800 else 0)
    return x, y, x + w, y + h


def tagged_elements(tags, footprints, link_items):
    """{element id: ([its linkgeom Items], [its Footprints])} of the model's own tagged elements."""
    wanted, out = {t.tagged for t in tags or () if not t.linked}, {}
    for k, group in enumerate((link_items[0][0] if link_items and link_items[0] else (), footprints or ())):
        for it in group:
            tag = it.element_id if k else it.tag
            if tag in wanted:
                out.setdefault(tag, ([], []))[k].append(it)
    return out


def _shows_tagged(v, t):
    """Whether a plan shows what the tag `t` tags, without which Revit does not draw the tag:
    of Snowdon's plans all 529 tags of ducts in the view's range print, and none of the 5 of ducts
    above it. An element whose place is not known (a linked model's) is taken to show."""
    found = state.TAGGED.get(t.tagged)
    if t.linked or not found or not v.view_range:
        return True
    from .linework import in_view
    hidden, filters = state.HIDDEN.get(v.view_id, ()), state.HIDDEN_FILTERS.get(v.view_id, ())
    items = [i for i in in_view(found[0], v) if i.category not in hidden and not any(f.matches(i.category, i.classification, i.values) for f in filters)]
    heights = [(i.verts[:, 2].min(), i.verts[:, 2].max()) for i in items] + [(f.zmin, f.zmax) for f in in_view(found[1], v, phase=False)]
    bottom, _column, *planes = v.view_range
    lo, hi = min(bottom, *planes), max(bottom, *planes)
    return any(z1 >= lo - 0.05 and z0 <= hi for z0, z1 in heights)


def _host_box(tag):
    """(x0, y0, x1, y1) plan box, model feet, of the model's own element `tag`; None where it has no mesh."""
    if not state.LINK_ITEMS:
        return None
    for it in state.LINK_ITEMS[0][0]:
        if it.tag == tag and len(it.verts):
            return (*it.verts[:, :2].min(axis=0), *it.verts[:, :2].max(axis=0))
    return None


def _enters(p, q, box):
    """Where the segment p-q first meets the box (x0, y0, x1, y1), as a fraction of it: 0 from
    inside, None where it misses."""
    lo, hi = 0.0, 1.0
    for a, d, b0, b1 in ((p[0], q[0] - p[0], box[0], box[2]), (p[1], q[1] - p[1], box[1], box[3])):
        if abs(d) < 1e-12:
            if not b0 <= a <= b1:
                return None
            continue
        u, w = sorted(((b0 - a) / d, (b1 - a) / d))
        lo, hi = max(lo, u), min(hi, w)
    return lo if lo <= hi else None


def _draw_tag_leader(page, v, t, axes):
    """A tag's leader from its label's box, by its elbow, to its end, in what its type ends one in
    (annotations.LeaderEnd): nothing where the label covers it all."""
    H = page.rect.height
    at = lambda p: np.array([to_sheet(v, p)[0] * PT, H - to_sheet(v, p)[1] * PT])
    head, elbow, end = at(t.head), at(t.leader[0]), at(t.leader[1])
    if t.attached and (box := _host_box(t.tagged)) is not None and t.outlined:
        u = _enters(t.leader[0], t.leader[1], box)  # an instance: to its outline, not into it
        if not u:
            return
        end = elbow + (end - elbow) * u
    box, pts = _label_box(v, t, axes), [head, elbow, end]
    if box is None:
        return
    label = (head[0] + box[0], head[1] + box[1], head[0] + box[2], head[1] + box[3])
    while len(pts) > 1 and label[0] <= pts[1][0] <= label[2] and label[1] <= pts[1][1] <= label[3]:
        pts = [head, *pts[2:]]  # a corner under the label
    if len(pts) < 2:
        return
    out = _enters(pts[1], pts[0], label)
    pts[0] = pts[1] + (pts[0] - pts[1]) * (1.0 if out is None else out)  # to the head, where the label lies beside it
    from .linework import halftone
    ink = halftone((0.0, 0.0, 0.0)) if t.category is not None and t.category in v.halftones else (0.0, 0.0, 0.0)
    ops = pdf.polyline_ops(page, [[tuple(p) for p in pts]], ink, LEADER_PT, cap=1)
    way = pts[-1] - pts[-2]
    length = math.hypot(*way)
    if t.end is not None and t.end.size and length > 1e-6:
        way, size = way / length, t.end.size * PT
        back = pts[-1] - way * size
        if t.end.kind == HEAVY_END:
            ops += pdf.polyline_ops(page, [[tuple(pts[-1]), tuple(back)]], ink, HEAVY_PT, cap=1)
        else:
            across = np.array([-way[1], way[0]]) * size * math.tan(t.end.angle / 2)
            ops += pdf.polyline_ops(page, [[tuple(back + across), tuple(pts[-1]), tuple(back - across)]], ink, LEADER_PT,
                                    **(dict(fill=ink, close=True) if t.end.filled else {}))
    pdf.stroke_raw(page, ops)


def draw_tags(page, v, tags, axes):
    """Tag labels centred on their head; a duct's label turns with the duct (orientation 2,
    'align with element'), kept readable: horizontal or reading bottom-to-top."""
    if not (v.view_basis and v.view_origin and v.crop):
        return 0
    H = page.rect.height
    (bx, by, _bz) = v.view_basis
    n = 0
    for t in tags:
        if t.owner_view != owner(v) or t.element_id in v.hidden_elements or not (t.text or t.graphics) or not in_crop(v, t.head):
            continue
        if t.graphics and t.category in state.HIDDEN.get(v.view_id, ()):
            continue
        if not _shows_tagged(v, t):
            continue
        x, y = to_sheet(v, t.head)
        if t.leader:
            _draw_tag_leader(page, v, t, axes)
        if t.graphics:
            n += _draw_tag_family(page, t.graphics, (x, y), t.values or {}, t.category in v.halftones)
            continue
        vertical = _upright(v, t, axes)
        symbol = (state.TAG_SYMBOLS or {}).get(t.symbol_id)
        if symbol is not None and (symbol.texts or symbol.labels):
            if draw_family_texts(page, (x, y), 90 if vertical else 0, symbol, t.values or {}):
                n += 1
                continue
        w = text_len(t.text, "helv", TAG_SIZE_PT)
        cx, cy = x * PT, H - y * PT
        mid = 0.35 * TAG_SIZE_PT  # half the cap height: baseline below the centre
        if vertical:
            put_text(page, (cx + mid, cy + w / 2), t.text, fontsize=TAG_SIZE_PT, fontname="helv", rotate=90)
        else:
            put_text(page, (cx - w / 2, cy + mid), t.text, fontsize=TAG_SIZE_PT, fontname="helv")
        n += 1
    return n


def _masks(over):
    """The masks and solid regions of `over`'s symbols [(place, curves)], an STRtree of them in
    sheet points."""
    from shapely import STRtree
    from shapely.geometry import Polygon
    shapes = []
    for place, curves in over:
        for c in curves:
            if getattr(c, "fill", None) is not None:
                rings = [[(x * PT, y * PT) for x, y in (place(p)[:2] for p in ring)] for ring in c.rings]
                shape = Polygon(rings[0], rings[1:])
                shapes.append(shape if shape.is_valid else shape.buffer(0))
    return STRtree(shapes)


def _uncovered(pts, masks):
    """The pieces of a polyline (points) that the shapes of `masks` (an STRtree) leave, in its order."""
    from shapely import unary_union
    from shapely.geometry import LineString
    line = LineString(pts)
    hit = masks.query(line, predicate="intersects")
    if not len(hit):
        return [pts]
    left = line.difference(unary_union(masks.geometries[hit]))
    return [np.array(g.coords) for g in getattr(left, "geoms", [left]) if g.geom_type == "LineString" and g.length > 1e-6]


def draw_curves(page, v, curves, over=()):
    """Detail lines of the viewport's view, clipped to its crop (whole curves kept or dropped),
    each in its line style's colour, pen and pattern (pens.style_*: a line style is a graphics
    style of the Lines category); black, 0.5 pt and solid where the style is not known. `over`:
    the symbols drawn over them, [(place, curves)]. A line in a pattern is cut by their masks and
    solid regions first, and each piece has the pattern's dash at both its ends: an MEP model's
    level lines start again at each pipe across them."""
    if not (v.view_basis and v.view_origin and v.crop):
        return 0
    path = state.PEN_PATH
    colours = pens.style_colours(path) if path else {}
    numbers = pens.style_pens(path) if path else {}
    dashes = pens.style_dashes(path) if path else {}
    groups: dict = {}
    n, masks = 0, None
    for c in curves:
        if c.owner_view != owner(v) or c.element_id in state.INVISIBLE or not any(in_crop(v, p) for p in c.points):
            continue
        pen = numbers.get(c.style)
        width = (pens.model_width_pt(path, pen, v.scale) if pen else None) or 0.5
        key = (colours.get(c.style, (0.0, 0.0, 0.0)), round(width, 3), dashes.get(c.style))
        pts = np.array([to_sheet(v, p) for p in c.points]) * PT
        n += 1
        if key[2] and over:
            masks = _masks(over) if masks is None else masks
            groups.setdefault(key, []).extend(_uncovered(pts, masks))
        else:
            groups.setdefault(key, []).append(pts)
    for (colour, width, dash), polylines in groups.items():
        x = np.concatenate([np.stack([p[:-1, 0], p[1:, 0]], 1) for p in polylines])
        y = np.concatenate([np.stack([p[:-1, 1], p[1:, 1]], 1) for p in polylines])
        stroke_segments(page, x, y, colour, width, dashes=dash)
    return n


def draw_regions(page, v, regions, curves):
    """Filled regions of the viewport's view: the boundary curves polygonised, filled solid in the
    type's colour (white when masking) or hatched in it with its pattern, no stroke (see fills.py).
    `curves`: the detail curves, or {element id: curve} of them."""
    from ..elements import patterns
    from .linework import HATCH_PT
    if not (regions and v.view_basis and v.view_origin):
        return 0
    by_id = curves if isinstance(curves, dict) else {c.element_id: c for c in curves or []}
    n = 0
    for r in regions:
        if r.owner_view != owner(v):
            continue
        segs = [tuple(tuple(round(x, 6) for x in to_sheet(v, p)) for p in by_id[i].points) for i in r.curve_ids if i in by_id]
        area = _region_area(segs)
        polys = getattr(area, "geoms", [area])
        if getattr(r, "grids", None):
            if r.opaque:
                _fill_polygons(page, polys, (1.0, 1.0, 1.0))
            # the pattern's origin at the view's: a drafting pattern's lengths on paper, a model
            # one's with the view's scale
            anchor = to_sheet(v, (0.0, 0.0, 0.0))
            dashes, dots = patterns.hatch(area, r.grids, anchor, v.scale if r.model_pattern else 1.0)
            if dashes or dots:
                x = np.array([(p[0], q[0]) for p, q in dashes] + [(p[0], p[0] + 0.1 / PT) for p in dots]) * PT
                y = np.array([(p[1], q[1]) for p, q in dashes] + [(p[1], p[1]) for p in dots]) * PT
                pen = getattr(r, "pen", None)
                width = pens.annotation_width_pt(state.PEN_PATH, pen) if state.PEN_PATH and pen else None
                stroke_segments(page, x, y, r.colour, width or HATCH_PT)
                n += 1
            continue
        n += _fill_polygons(page, polys, r.colour)
    return n


def _region_area(segs):
    """The area a region's boundary curves enclose: a loop inside another is a hole in it, one
    inside that an island (the white rooms of an MEP model's earthing schematics, in their grey zone)."""
    from ..elements.families import _region_rings
    from shapely import Polygon
    from shapely.ops import polygonize
    area = Polygon()
    for ring in _region_rings(polygonize(segs)):
        area = area.symmetric_difference(Polygon(ring))
    return area


def _fill_polygons(page, polys, colour):
    """Fills shapely polygons in sheet feet, their holes left out; how many it filled."""
    H, n = page.rect.height, 0
    shape = page.new_shape()
    for poly in polys:
        if poly.is_empty:
            continue
        for ring in (poly.exterior, *poly.interiors):
            shape.draw_polyline([pdf.Point(x * PT, H - y * PT) for x, y in ring.coords])
        n += 1
    shape.finish(color=None, fill=colour, width=0, even_odd=True)
    shape.commit()
    return n


DIMENSION_CATEGORY = -2000260  # OST_Dimensions
# A dimension's text over its offset from the line, x its size: Revit sets the text box, not the
# baseline, at the offset. Its 7, 10 and 14 pt texts lie 0.27, 0.08 and 0.19 of the size higher
# (an MEP model's PDF), another's 10 pt Verdana 0.18; no rule found for the difference: their mean
DIMENSION_RISE = 0.18
# a line leaning less than this either way reads up the page: one 0.01 degrees past upright does in
# Revit's print of an MEP model (radians; how far past Revit goes on doing so is not known)
NEARLY_UPRIGHT = 0.01
DIMENSION_DROP = 0.957  # a line of text below: its baseline from the offset (the 10 pt ones)


def draw_dimensions(page, v, dims):
    """Dimensions of the viewport's view in its crop (elements/dimensions.py)."""
    if not (dims and v.view_basis and v.view_origin and v.crop) or DIMENSION_CATEGORY in state.HIDDEN.get(v.view_id, ()):
        return 0
    n = 0
    for d in dims:
        if d.owner_view != owner(v) or d.element_id in v.hidden_elements or not any(in_crop(v, p) for p in d.ends):
            continue
        a, b = (np.array(to_sheet(v, p)) * PT for p in d.ends)
        length = math.hypot(*(b - a))
        if length < 1e-6:
            continue
        along = (b - a) / length
        up = np.array([-along[1], along[0]])
        if d.radial:
            _draw_radius(page, d.style, a, b, along, up)
        elif d.arc:
            along = _draw_angle(page, v, d)
        else:
            _draw_linear(page, v, d, a, b, along, up)
        for t in d.texts:
            _draw_dimension_text(page, v, d.style, t, along)
        n += 1
    return n


def _dimension_pen(category):
    """(colour, width) of a dimension type's lines or ticks, by its own category's annotation pen."""
    path = state.PEN_PATH
    pen = (pens.category_pens(path).get(category) or {}).get(pens.PROJECTION) if path else None
    colour = (pens.category_colours(path).get(category) or {}).get(pens.PROJECTION) if path else None
    return colour or (0, 0, 0), (pens.annotation_width_pt(path, pen) if pen else None) or 0.24


def _dimension_lines(page, lines, pen):
    if lines:
        s = np.array(lines)  # (n, 2 ends, xy)
        stroke_segments(page, s[:, :, 0], s[:, :, 1], *pen)


def _draw_linear(page, v, d, a, b, along, up):
    s = d.style
    over = s.line_extension * PT
    lines, ticks = [(a - along * over, b + along * over)], []
    for w in d.witnesses:
        at = np.array(to_sheet(v, w.at)) * PT
        lines += _witness_lines(v, s, w, at, up)
        # a string's arrows point outwards at its ends and, between, both ways
        if math.hypot(*(at - a)) > 1e-3:
            ticks.append((at, along))
        if math.hypot(*(at - b)) > 1e-3:
            ticks.append((at, -along))
    _dimension_lines(page, lines, _dimension_pen(s.line_category))
    _draw_ticks(page, s, ticks, along, up)


def _witness_lines(v, s, w, at, up):
    rise = float((np.array(to_sheet(v, w.ref)) * PT - at) @ up)  # the element from the line
    side = up if rise >= 0 else -up
    lines = [(at, at - side * s.witness_extension * PT)]
    gap = w.gap * PT
    if w.fixed:
        lines.append((at, at + side * gap))
    elif not w.crosses and abs(rise) > gap:
        lines.append((at, at + side * (abs(rise) - gap)))
    return lines


def _draw_angle(page, v, d):
    """An angular dimension: its arc, run on along its ends' tangents. Returns the direction of the
    arc at its middle, which its text lies along."""
    s = d.style
    points = [np.array(to_sheet(v, p)) * PT for p in d.arc]
    centre = np.array(to_sheet(v, d.centre)) * PT
    lines = list(zip(points[:-1], points[1:]))
    unit = lambda q: q / (math.hypot(*q) or 1.0)
    pen = _dimension_pen(s.line_category)
    for end, inner in ((points[0], points[1]), (points[-1], points[-2])):
        out = unit(end - centre)
        way = np.array([-out[1], out[0]])
        if way @ (end - inner) < 0:
            way = -way
        lines.append((end, end + way * s.line_extension * PT))
        _draw_ticks(page, s, [(end, way)], way, np.array([-way[1], way[0]]))
    for w in d.witnesses:
        at = np.array(to_sheet(v, w.at)) * PT
        lines += _witness_lines(v, s, w, at, unit(at - centre))
    _dimension_lines(page, lines, pen)
    middle = unit(np.array(to_sheet(v, d.texts[0].at)) * PT - centre)
    return np.array([-middle[1], middle[0]])


def _draw_radius(page, s, centre, end, along, up):
    lines = [(centre, end)]
    # the centre mark: the diagonals of a square on the line, centre_mark a side
    for q in (along + up, along - up):
        if s.centre_mark:
            lines.append((centre - q * s.centre_mark * PT / 2, centre + q * s.centre_mark * PT / 2))
    _dimension_lines(page, lines, _dimension_pen(s.line_category))
    _draw_ticks(page, s, [(end, along)], along, up)


def _draw_ticks(page, s, ticks, along, up):
    """The type's tick at each (point, direction): an arrow pointing along it, or a 45 degree
    stroke; other kinds (dots, triangles, heavy ends) as the stroke."""
    from ..elements import dimensions
    if s.tick_type is None or not s.tick_size:
        return
    colour, width = _dimension_pen(s.tick_category)
    size = s.tick_size * PT
    if s.tick_type != dimensions.ARROW:
        half = (along + up) * size / 2
        _dimension_lines(page, [(at - half, at + half) for at in {tuple(p.round(3)): p for p, _way in ticks}.values()], (colour, width))
        return
    H = page.rect.height
    spread = size * math.tan(s.tick_angle / 2)
    ops = ""
    for at, way in ticks:
        base, across = at - way * size, np.array([-way[1], way[0]]) * spread
        barbs = [tuple(p * (1, -1) + (0, H)) for p in (base + across, at, base - across)]
        ops += pdf.polyline_ops(page, [barbs], colour, width, **(dict(fill=colour, close=True) if s.tick_filled else {}))
    pdf.stroke_raw(page, ops)


def _draw_dimension_text(page, v, s, t, along):
    """A value centred at its place along the line, over it, reading from the page's bottom or right."""
    upright = abs(along[0]) < NEARLY_UPRIGHT
    if along[1] < 0 if upright else along[0] < 0:
        along = -along
    up = np.array([-along[1], along[0]])
    at = np.array(to_sheet(v, t.at)) * PT + (along * t.offset[0] + up * t.offset[1]) * v.scale * PT
    font, size = (s.family, s.bold, s.italic), s.size_pt
    turn = pdf.Matrix(s.width_factor, 0, 0, 1, 0, 0) * pdf.Matrix(math.degrees(math.atan2(along[1], along[0])))
    offset = s.text_offset * PT
    colour = _dimension_pen(s.line_category)[0]
    first = offset + DIMENSION_RISE * size
    for text, height in ((t.above, first + LINE_PITCH * size), (t.value, first), (t.below, -offset - DIMENSION_DROP * size)):
        if text:
            half = text_len(text, font, size) * s.width_factor / 2
            x, y = at - along * half + up * height
            point = pdf.Point(x, page.rect.height - y)
            put_text(page, point, text, fontsize=size, fontname=font, color=colour, morph=(point, turn))


def draw_room_tags(page, v, tags, style=None):
    """Room tags of the viewport's view in its crop (see roomtags.py), all sizes paper points."""
    if not (tags and v.view_basis and v.view_origin and v.crop):
        return 0
    from ..elements import roomtags
    st = style or state.ROOM_TAG_STYLE or roomtags.TagStyle()
    H = page.rect.height
    S = lambda p: pdf.Point(to_sheet(v, p)[0] * PT, H - to_sheet(v, p)[1] * PT)
    bold, plain = (st.font_name, True, False), (st.font_name, False, False)
    n = 0
    for t in tags:
        if t.owner_view != owner(v) or t.element_id in v.hidden_elements or not t.number or not in_crop(v, t.head or t.point):
            continue
        category = st.categories.get(t.symbol) or ROOM_TAGS
        ink = _ink(v, category)
        end = S(t.point)
        cx = end.x
        if t.head:
            head, elbow = S(t.head), S(t.elbow)
            shape = page.new_shape()
            shape.draw_polyline([head, elbow, end])
            shape.finish(color=ink, width=0.24, closePath=False)
            d = end - elbow if abs(end - elbow) > 1e-6 else end - head
            L = math.hypot(d.x, d.y)
            if L > 1e-6:
                shape.draw_line(end - d * (9 / L), end)
                shape.finish(color=ink, width=2.52, lineCap=0, closePath=False)
            shape.commit()
            cx = head.x
            if elbow.y > head.y + 0.5:  # elbow below on the page: the tag above the head
                base = head
            elif elbow.y < head.y - 0.5:
                base = pdf.Point(head.x, head.y + 37.1)
            else:
                w = max(2 * st.box_half_w, text_len(t.name, bold, st.font_size)) / 2
                cx = head.x + w if elbow.x < head.x else head.x - w
                base = pdf.Point(cx, head.y + 18.7)
            base = pdf.Point(cx, base.y)
        else:
            base = pdf.Point(end.x, end.y + st.box_y_offset)
        drawn = st.graphics.get(t.symbol)
        if drawn is not None:  # its type's family, its origin box_y_offset above the box's foot
            n += _draw_tag_family(page, drawn, (base.x / PT, (H - base.y + st.box_y_offset) / PT),
                                  {roomtags.ROOM_NAME: t.name, roomtags.ROOM_NUMBER: t.number}, category in v.halftones)
            continue
        shape = page.new_shape()
        shape.draw_rect(pdf.Rect(base.x - st.box_half_w, base.y - st.box_h, base.x + st.box_half_w, base.y))
        shape.finish(color=ink, width=0.24)
        shape.commit()
        for text, font, dy in ((t.number, plain, st.num_dy), (t.name, bold, st.name_dy)):
            w = text_len(text, font, st.font_size)
            put_text(page, (base.x - w / 2, base.y - dy), text, fontsize=st.font_size, fontname=font, color=ink)
        n += 1
    return n


def _draw_tag_family(page, drawn, origin, values, pale=False):
    """A tag's family graphics (roomtags._graphics) with its origin at `origin`, sheet feet: each
    label's parts filled from `values` ({parameter id: text}), a label left with none not drawn."""
    from ..elements.titleblock import label_lines
    curves, labels = drawn
    texts = []
    for ft, parts in labels:
        if parts:
            lines = label_lines(parts, values.get)
            if not lines:
                continue
            styles = [ln[1:] for ln in ft.lines] or [(False, False, 0, 0, None)]
            ft = dataclasses.replace(ft, lines=[(text, *styles[min(i, len(styles) - 1)]) for i, text in enumerate(lines)])
        texts.append(ft)
    ox, oy = origin
    _draw_family(page, lambda p: (ox + p[0], oy + p[1]), curves, texts, pale)
    return 1


def tag_axes(footprints):
    """Each duct's plan run for its tag's direction: its centreline, else its box's longer side."""
    axes = {}
    for f in footprints or []:
        if f.class_name == "FlexDuct":
            continue  # Revit prints flex-duct tags horizontal (Snowdon restrooms)
        if f.axis is not None:
            axes[f.element_id] = f.axis
        elif f.class_name == "Duct":
            x0, y0, x1, y1 = f.shape.bounds
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            axes[f.element_id] = ((x0, cy), (x1, cy)) if x1 - x0 >= y1 - y0 else ((cx, y0), (cx, y1))
    return axes
