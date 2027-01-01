"""Sheet coordinates and the low-level drawing every part of a sheet uses: model point to sheet,
segment clipping, segments stroked as raw content streams, line patterns, leaders. 1 sheet foot = 864 pt."""
import math

import numpy as np

from .. import pdf
from . import state


PT = 864.0


def _clip_to_rect(x, y, rect):
    """Liang-Barsky clip of N segments (x, y: (N, 2) end coordinates) to rect (x0, y0, x1, y1):
    (keep mask, clipped x, clipped y); segments left with no length are dropped."""
    x0, y0, x1, y1 = rect
    dx, dy = x[:, 1] - x[:, 0], y[:, 1] - y[:, 0]
    t0, t1 = np.zeros(len(x)), np.ones(len(x))
    ok = np.ones(len(x), bool)
    with np.errstate(divide="ignore", invalid="ignore"):
        for pd, qd in ((-dx, x[:, 0] - x0), (dx, x1 - x[:, 0]), (-dy, y[:, 0] - y0), (dy, y1 - y[:, 0])):
            r = qd / pd
            par = pd == 0
            ok &= ~(par & (qd < 0))
            t0 = np.where(~par & (pd < 0), np.maximum(t0, r), t0)
            t1 = np.where(~par & (pd > 0), np.minimum(t1, r), t1)
    ok &= t0 < t1
    cx = np.stack([x[:, 0] + t0 * dx, x[:, 0] + t1 * dx], 1)
    cy = np.stack([y[:, 0] + t0 * dy, y[:, 0] + t1 * dy], 1)
    return ok, cx, cy


def stroke_segments(page, x, y, colour, width, cap=1, dashes=None, out=None):
    """Stroke N line segments given by (N, 2) PDF-space x, y (points, y up) as one content stream
    of raw path operators: a Shape's draw_line costs about 0.15 ms a segment, this a few
    microseconds. With `out` (a list), the operators are added to it instead, for one
    pdf.stroke_raw of many strokes (each call adds a content stream to the page)."""
    ops = stroke_ops([(x, y, colour, width, cap, dashes)])
    if not ops:
        return
    if out is not None:
        out.append(ops)
    else:
        pdf.stroke_raw(page, ops)


_SEGMENT = "%.3f %.3f m %.3f %.3f l\n"


def stroke_ops(strokes):
    """The path operators of `strokes` [(x, y, colour, width, cap, dashes)], each as
    stroke_segments draws it, in order: all of them formatted at once (a plan's thousands of
    strokes, an element and pen each, cost more called one by one than their numbers)."""
    if state.CLEAN_LINES:
        return clean_ops(strokes)
    heads, counts, nums = [], [], []
    for x, y, colour, width, cap, dashes in strokes:
        if not len(x):
            continue
        if isinstance(dashes, tuple):  # a line pattern (pens.line_patterns): explicit dashes, butt ends
            x, y = fitted_dashes(np.asarray(x, float), np.asarray(y, float), dashes)
            dashes, cap = None, 0
            if not len(x):
                continue
        dash_cmd = f"[{dashes}] 0 d" if dashes else "[] 0 d"
        heads.append(f"q {width:g} w {cap} J {colour[0]:.4g} {colour[1]:.4g} {colour[2]:.4g} RG {dash_cmd}\n")
        counts.append(len(x))
        x, y = np.asarray(x, float), np.asarray(y, float)
        nums.append(np.stack([x[:, 0], y[:, 0], x[:, 1], y[:, 1]], 1).ravel())
    if not heads:
        return ""
    nums = np.concatenate(nums).astype(np.float64)
    native = _native_text()
    if native is not None:  # the same text (strokes.rs), several times faster
        return native(heads, np.array(counts, np.int64).tobytes(), nums.tobytes())
    return "".join(h.replace("%", "%%") + _SEGMENT * n + "S Q\n" for h, n in zip(heads, counts)) % tuple(nums.tolist())


SNAP = 0.01  # points: line ends this close are one point when lines are chained (clean lines)
MITER_LIMIT = 4  # corners sharper than about 29 degrees are cut square, not drawn to a long point


def clean_ops(strokes) -> str:
    """stroke_ops with clean lines (state.CLEAN_LINES): each stroke's segments chained into
    polylines (chains), the same line drawn twice drawn once, and the corners mitred (0 j),
    rather than every segment a path of its own whose round ends overlap at corners; a line
    pattern runs on along a chain, around its corners, rather than starting again at every
    segment. Strokes of one style (colour, width, ends, dashes) are drawn as one, where the first
    of them was: a wall's layers and its cut and projected lines then meet at its corners too
    (test02's plan: 5 heads of 12 strokes alike). What each covers is the same; only its corners
    and dashes, and which of two lines of different styles drawn over one another is on top, differ."""
    styles: dict = {}
    for x, y, colour, width, cap, dashes in strokes:
        if len(x):
            key = (tuple(colour), width, cap, dashes)
            styles.setdefault(key, []).append((np.asarray(x, float).reshape(-1, 2), np.asarray(y, float).reshape(-1, 2)))
    out = []
    for (colour, width, cap, dashes), parts in styles.items():
        paths = chains(np.concatenate([p[0] for p in parts]), np.concatenate([p[1] for p in parts]))
        if isinstance(dashes, tuple):  # a line pattern: explicit dashes, butt ends, as stroke_ops
            paths = [d for path in paths for d in path_dashes(path, dashes)]
            dashes, cap = None, 0
            if not paths:
                continue
        dash_cmd = f"[{dashes}] 0 d" if dashes else "[] 0 d"
        out.append(f"q {width:g} w {cap} J 0 j {MITER_LIMIT} M {colour[0]:.4g} {colour[1]:.4g} {colour[2]:.4g} RG {dash_cmd}\n")
        for pts, closed in paths:
            out.append(" ".join(f"{px:.3f} {py:.3f} {'m' if i == 0 else 'l'}" for i, (px, py) in enumerate(pts))
                       + (" h\n" if closed else "\n"))
        out.append("S Q\n")
    return "".join(out)


def chains(x, y, snap=SNAP) -> list:
    """N segments ((N, 2) x, y) as polylines [([(x, y)], closed)]: segments that meet end to end
    (within `snap`) followed on, at a point where more meet the straightest way on; a segment
    drawn twice (either way round) kept once; points between two segments in line left out.
    Segments of no length stay as they are (a round end draws them as dots)."""
    keys = np.round(np.stack([x.ravel(), y.ravel()], 1) / snap).astype(np.int64)
    _u, first, node = np.unique(keys, axis=0, return_index=True, return_inverse=True)
    node = node.reshape(-1).tolist()
    at = np.stack([x.ravel(), y.ravel()], 1)[first].tolist()  # each point where first met
    ends, seen, dots = [], set(), []
    for i in range(len(x)):
        a, b = node[2 * i], node[2 * i + 1]
        if a == b:
            dots.append(([at[a], at[a]], False))
        elif (min(a, b), max(a, b)) not in seen:
            seen.add((min(a, b), max(a, b)))
            ends.append((a, b))
    meets: dict = {}
    for e, (a, b) in enumerate(ends):
        meets.setdefault(a, []).append(e)
        meets.setdefault(b, []).append(e)
    used = [False] * len(ends)

    def onward(path, came):
        """Follow on from path's last point, `came` the point before it."""
        while True:
            n = path[-1]
            (cx, cy), (px, py) = at[came], at[n]
            best, turn = None, -2.0
            for e in meets[n]:
                if used[e]:
                    continue
                m = ends[e][1] if ends[e][0] == n else ends[e][0]
                (qx, qy) = at[m]
                d0, d1 = math.hypot(px - cx, py - cy), math.hypot(qx - px, qy - py)
                c = ((px - cx) * (qx - px) + (py - cy) * (qy - py)) / (d0 * d1)
                if c > turn:
                    best, turn = (e, m), c
            if best is None:
                return
            used[best[0]] = True
            came = n
            path.append(best[1])

    out = []
    for e, (a, b) in enumerate(ends):
        if used[e]:
            continue
        used[e] = True
        path = [a, b]
        onward(path, a)
        if path[-1] != a:  # not closed: on from the other end too
            back = [b, a]
            onward(back, b)
            path = back[:1:-1] + path
        closed = len(path) > 3 and path[0] == path[-1]
        out.append((_straightened([at[n] for n in path], closed), closed))
    return out + dots


def _straightened(pts, closed):
    """`pts` without the points between two segments in line (one line drawn in pieces)."""
    keep = [pts[0]]
    for i in range(1, len(pts) - 1):
        (ax, ay), (bx, by), (cx, cy) = keep[-1], pts[i], pts[i + 1]
        cross = (bx - ax) * (cy - by) - (by - ay) * (cx - bx)
        dot = (bx - ax) * (cx - bx) + (by - ay) * (cy - by)
        if abs(cross) > 1e-6 * max(math.hypot(bx - ax, by - ay) * math.hypot(cx - bx, cy - by), 1e-12) or dot <= 0:
            keep.append(pts[i])
    keep.append(pts[-1])
    return keep


def dash_spans(length, pattern):
    """[(from, to)] of the dashes along a line `length` points long in a line pattern (dash, gap,
    ... points, starting with a dash), as Revit places them: every dash and gap at its own size
    but the first and last, which are the pattern's first dash, alike, and take up what the whole
    repeats leave, (length - n x repeat + dash) / 2 each. Snowdon's grids (36 9 9 9) start and end
    with 45.14 pt on 1,881.27 and 35.82 on 854.63, as this gives; test02's door swing, 18 pt
    lines in 9 / 9, with 4.5. A line shorter than a repeat is solid."""
    repeat = float(sum(pattern))
    n = int(length / repeat + 1e-6) if repeat > 0 else 0
    if not n:
        return [(0.0, length)]
    first = (length - n * repeat + float(pattern[0])) / 2
    edges = np.concatenate([[0.0], np.cumsum(pattern)]).tolist()
    start, out = first - float(pattern[0]), [(0.0, first)]
    for k in range(n):
        for i in range(2, len(pattern), 2):  # the repeat's other dashes, then the next repeat's first
            out.append((start + k * repeat + edges[i], start + k * repeat + edges[i + 1]))
        at = start + (k + 1) * repeat
        out.append((at, at + float(pattern[0]) if k < n - 1 else length))
    return out


def path_dashes(path, pattern):
    """The dashes [([(x, y)], False)] of a polyline (pts, closed) drawn in a line pattern
    (dash_spans), the pattern running on along the polyline; a dash over a corner bends around
    it."""
    pts, _closed = path
    seg = [math.hypot(q[0] - p[0], q[1] - p[1]) for p, q in zip(pts, pts[1:])]
    along = np.concatenate([[0.0], np.cumsum(seg)]).tolist()
    total = along[-1]
    if total < 1e-9:
        return []

    def point(s):
        i = min(int(np.searchsorted(along, s, side="right")) - 1, len(seg) - 1)
        t = (s - along[i]) / seg[i] if seg[i] else 0.0
        (x0, y0), (x1, y1) = pts[i], pts[i + 1]
        return (x0 + t * (x1 - x0), y0 + t * (y1 - y0)), i

    out = []
    for a, b in dash_spans(total, pattern):
        (pa, ia), (pb, ib) = point(a), point(b)
        out.append(([pa] + [tuple(p) for p in pts[ia + 1:ib + 1] if tuple(p) != pb] + [pb], False))
    return out


def _native_text():
    """The extension's stroke_text, or None without it (RVT_PRT_PY_STROKES=1: Python's, the
    reference)."""
    import os
    if os.environ.get("RVT_PRT_PY_STROKES") == "1":
        return None
    try:
        from .. import _native  # type: ignore[attr-defined]
        return _native.stroke_text
    except (ImportError, AttributeError):
        return None


def _joined_runs(x, y, tol=0.01):
    """Consecutive segments that continue one another (the next starts where one ends, in the
    same direction) joined into one: hidden-line removal leaves a line in pieces, and a pattern
    is fitted to the whole line."""
    if len(x) < 2:
        return x, y
    out_x, out_y = [list(x[0])], [list(y[0])]
    for (x0, x1), (y0, y1) in zip(x[1:].tolist(), y[1:].tolist()):
        px, py = out_x[-1], out_y[-1]
        d0 = np.array([px[1] - px[0], py[1] - py[0]])
        d1 = np.array([x1 - x0, y1 - y0])
        n0, n1 = np.hypot(*d0), np.hypot(*d1)
        if (abs(x0 - px[1]) < tol and abs(y0 - py[1]) < tol and n0 > 0 and n1 > 0
                and abs(d0[0] * d1[1] - d0[1] * d1[0]) < tol * max(n0, n1) and d0 @ d1 > 0):
            px[1], py[1] = x1, y1
        else:
            out_x.append([x0, x1]), out_y.append([y0, y1])
    return np.array(out_x), np.array(out_y)


def fitted_dashes(x, y, pattern):
    """(x, y) of the dashes of N segments ((N, 2) points) drawn in a line pattern (dash_spans).
    Pieces of one line (hidden-line removal) are joined first."""
    x, y = _joined_runs(x, y)
    if sum(pattern) <= 0:
        return x, y
    xs, ys = [], []
    for (x0, x1), (y0, y1) in zip(x.tolist(), y.tolist()):
        L = math.hypot(x1 - x0, y1 - y0)
        if L < 1e-9:
            continue
        for a, b in dash_spans(L, pattern):
            xs.append((x0 + a / L * (x1 - x0), x0 + b / L * (x1 - x0)))
            ys.append((y0 + a / L * (y1 - y0), y0 + b / L * (y1 - y0)))
    return np.array(xs).reshape(-1, 2), np.array(ys).reshape(-1, 2)


def to_sheet(v, p):
    """Model point -> sheet feet through the viewport's view (origin, basis) and placement."""
    (bx, by, _bz), o = v.view_basis, v.view_origin
    d = (p[0] - o[0], p[1] - o[1], p[2] - o[2])
    vx = d[0] * bx[0] + d[1] * bx[1] + d[2] * bx[2]
    vy = d[0] * by[0] + d[1] * by[1] + d[2] * by[2]
    return v.offset[0] + v.scale * vx, v.offset[1] + v.scale * vy


def owner(v):
    """The view that owns the notes, tags, dimensions, symbols and detail lines a viewport shows:
    its own, or the one a dependent view is of (View.m_primaryViewId)."""
    return getattr(v, "primary_id", None) or v.view_id


def in_crop(v, p):
    (bx, by, _bz), o = v.view_basis, v.view_origin
    d = (p[0] - o[0], p[1] - o[1], p[2] - o[2])
    vx = d[0] * bx[0] + d[1] * bx[1] + d[2] * bx[2]
    vy = d[0] * by[0] + d[1] * by[1] + d[2] * by[2]
    x0, y0, x1, y1 = v.crop
    return x0 <= vx <= x1 and y0 <= vy <= y1


def arrow(tip, tail, size=5.0):
    """A filled arrowhead's outline at `tip` pointing away from `tail` (points), closed."""
    dx, dy = tip[0] - tail[0], tip[1] - tail[1]
    n = math.hypot(dx, dy) or 1
    ux, uy = dx / n, dy / n
    a = (tip[0] - size * ux + size * 0.35 * uy, tip[1] - size * uy - size * 0.35 * ux)
    b = (tip[0] - size * ux - size * 0.35 * uy, tip[1] - size * uy + size * 0.35 * ux)
    return [tip, a, b, tip]


def draw_leader(page, v, points, arrowhead=True, start=None):
    """A leader through model points (first to last), arrow at the last; `start` (page
    points) in place of the first."""
    H = page.rect.height
    pts = [(to_sheet(v, p)[0] * PT, H - to_sheet(v, p)[1] * PT) for p in points]
    if start is not None:
        pts[0] = start
    ops = pdf.polyline_ops(page, [pts], (0, 0, 0), 0.5)  # as a Shape's draw_polyline and finish wrote them
    if arrowhead and len(pts) >= 2:
        ops += pdf.polyline_ops(page, [arrow(pts[-1], pts[-2])], (0, 0, 0), 0.5, fill=(0, 0, 0), close=True)
    pdf.stroke_raw(page, ops)
