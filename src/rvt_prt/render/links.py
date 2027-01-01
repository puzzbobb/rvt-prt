"""Links in a print: a plan's elevation and section marks go to the viewport that shows the
elevation's or section's view, on its sheet's page or on their own. Revit's own PDF export makes
none.

A mark's view is its Viewer's m_dbViewId (datums.py); the viewport that shows it is the first of
that view on the printed sheets (oracle/test02's A101: its plans' four elevation arrows and section
line go to the five viewports beside them). Marks whose view is on no printed sheet link nowhere.
Sheets printed each to its own file link to each other's files, by name (file_links).
Links are placed in sheet coordinates, which the page's PDF space is in points (render.sheet), so
they are added to the joined document, in the main process: a sheet's worker has no other pages to
link to.
"""
import math

from .annotate import datum_marks
from .primitives import PT

GROW = 2 / 25.4 / 12  # around a mark's line, on paper (feet): 2 mm to click within


def sheet_links(sheets):
    """{page index: [((x0, y0, x1, y1), target page index, (x, y) target point or None)]} of the
    sheets' elevation and section marks (annotate.datum_marks, as drawn), `sheets` in page order,
    in the pages' PDF space (points, y up); a target point is its viewport's top left."""
    shows = {}
    for i, s in enumerate(sheets):
        for v in s.viewports:
            at = (v.frame[0] * PT, v.frame[3] * PT) if v.frame else None
            shows.setdefault(v.view_id, (i, at))
    out = {}
    for i, s in enumerate(sheets):
        for v in s.viewports:
            if v.drafting:
                continue  # drawn without datums (render.sheet)
            for kind, data, view in datum_marks(v):
                to = shows.get(view) if view is not None else None
                if kind not in ("line", "arrow") or to is None:
                    continue
                out.setdefault(i, []).extend((tuple(c * PT for c in box), *to) for box in boxes(*data[:2]))
    return {i: _first(items) for i, items in out.items()}


def _first(items):
    """`items` with only the first link of each box: sections drawn along one line (test02's
    Coarse, Medium and Fine views of Section 1) go to the first of their views."""
    seen = set()
    return [t for t in items if not (t[0] in seen or seen.add(t[0]))]


def file_links(sheets, ext="pdf"):
    """sheet_links of `sheets` printed each to its own file: {sheet index: [(box, target, point)]},
    a target 0 (the sheet's own page) or the file another sheet is printed to (pool.sheet_file),
    beside it."""
    from .pool import sheet_file
    return {i: [(box, 0 if to == i else sheet_file(sheets[to], ext), at) for box, to, at in items]
            for i, items in sheet_links(sheets).items()}


def boxes(p, q, grow=GROW, most=64):
    """Boxes (x0, y0, x1, y1) that cover the segment p-q grown by `grow`: one where it runs along
    an axis, else one for each piece of it about 2 `grow` long (at most `most`), so that a long
    diagonal section line is not a link over the sheet it crosses."""
    dx, dy = q[0] - p[0], q[1] - p[1]
    n = 1 if min(abs(dx), abs(dy)) <= 2 * grow else min(most, math.ceil(math.hypot(dx, dy) / (2 * grow)))
    out = []
    for k in range(n):
        a = (p[0] + dx * k / n, p[1] + dy * k / n)
        b = (p[0] + dx * (k + 1) / n, p[1] + dy * (k + 1) / n)
        out.append((min(a[0], b[0]) - grow, min(a[1], b[1]) - grow, max(a[0], b[0]) + grow, max(a[1], b[1]) + grow))
    return out
