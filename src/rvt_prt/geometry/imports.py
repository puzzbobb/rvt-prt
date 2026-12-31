"""Imported and linked CAD files (DWG, DXF, DGN) as Revit last drew them, read from the model
itself: the CAD file is not needed.

An ImportInstance (m_ownerDBViewId: the view it was imported into, or -1 for one placed in the
model, which every plan reaching its height shows) has saved graphics (channel 103) that are an
instance of a MasterImportSymbol, whose graphics are the drawing in its own units; a block in it
is an instance of a SlaveImportSymbol, and so on down. Each entity's m_GInfo.m_categoryId is its
graphics style (GStyleElem): the CAD layer's, or one made for an entity with a colour, weight or
line type of its own (m_gstyleType 3, its category the layer's). Pens, colours and dashes are read
from it as from any style (model.pens).

- Lines: GLine, GArc, GEllipse, GPolyLine and GNurbSpline (control points m_ctrlPoints with
  weights, m_Knots, m_Degree). A polyline flagged as not printed (savedgraphics.GINFO_NOT_PRINTED)
  is a block's extent.
- Fills: a polyline with m_bFilled (arrow heads), and the Faces of a Geometry, each with a GFilling: solid, or
  hatched by the FillGrids of its FillPatternData, in the drawing's units.
- Text: GText, lines m_textFragments, m_height one line's height (the font's ascent and descent, m_descent),
  m_width the widest line's, m_multiLineHeight all of them. m_textAlign holds the flags of
  Windows' SetTextAlign: & 6 is 0 left, 2 right, 6 centre; & 24 is 0 top, 8 bottom, 24 (with 32)
  middle.

GPolyMesh (a 3D face mesh) is not read.
"""
from typing import NamedTuple

import numpy as np

MODULES = ("imports", "patterns")
DEPTH = 12  # blocks in blocks


class Text(NamedTuple):
    lines: tuple
    point: tuple  # model feet, plan
    base: tuple  # the way it reads, its length 1
    align: int
    height: float  # one line's, feet: its font's ascent and descent
    descent: float
    width: float  # the widest line's, feet
    total: float  # all the lines', feet
    font: tuple  # (family, bold, italic)
    style: int


class Import(NamedTuple):
    element_id: int
    category: int  # its own: Revit makes one for each CAD file, its layers subcategories
    view: int | None  # the view it belongs to, None for one in the model
    low: float
    high: float  # its heights, feet
    points: np.ndarray  # (n, 2) plan x / y, feet, of its polylines one after another
    counts: np.ndarray  # (k,) each polyline's points
    styles: np.ndarray  # (k,) each polyline's graphics style
    fills: list  # [([ring (k, 2)], graphics style)]
    texts: list  # [Text]


def read(rf, path):
    """[Import], disk-cached against the decoders' source."""
    from ..core import diskcache
    from ..elements import savedgraphics
    return diskcache.cached(path, "imports", MODULES + savedgraphics.MODULES, lambda: _read(path))


def _read(path):
    from ..core import objgraph
    from ..elements import savedgraphics
    path = str(path)
    owners = {eid: objgraph.ref(g.objects[0].fields.get("m_ownerDBViewId"))
              for eid, g in objgraph.elements(path, ("ImportInstance",))}
    if not owners:
        return []
    link = savedgraphics.Link(path)
    fonts = {}
    for eid, g in objgraph.elements(path, ("FontElem",)):
        name = next((o.fields["m_name"] for o in g.objects if "m_name" in o.fields and "m_size" in o.fields), None)
        if name:
            fonts[eid] = name
    symbols, out = {}, []
    for eid, view in owners.items():
        g, placed = link.graph(eid, keep=False), link.instance(eid)
        if g is None or placed is None:
            continue
        f = g.objects[0].fields
        parts = _Parts()
        _place(link, symbols, fonts, placed[0], placed[1], parts, 0)
        box = f.get("m_bBox") or [[0, 0, 0], [0, 0, 0]]
        out.append(Import(eid, objgraph.ref(f["m_GInfo"]["m_categoryId"]) or 0, view, box[0][2], box[1][2],
                          *(np.concatenate(a) if a else empty for a, empty in (
                              (parts.points, np.zeros((0, 2))), (parts.counts, np.zeros(0, np.int64)), (parts.styles, np.zeros(0, np.int64)))),
                          parts.fills, parts.texts))
    return out


class _Parts:
    """A drawing's or a block's own graphics, and the blocks placed in it."""

    def __init__(self):
        self.points, self.counts, self.styles, self.fills, self.texts, self.blocks = [], [], [], [], [], []


def _place(link, symbols, fonts, sym, m, out, depth):
    """Adds the graphics of the symbol `sym` placed by `m` (4x4) to `out`, its blocks' too."""
    if depth > DEPTH:
        return
    if sym not in symbols:
        symbols[sym] = _symbol(link, fonts, sym)
    own = symbols[sym]
    if own is None:
        return
    a, o = m[:2, :3], m[:2, 3]
    out.points += [p @ a.T + o for p in own.points]
    out.counts += own.counts
    out.styles += own.styles
    out.fills += [([r @ a.T + o for r in rings], style) for rings, style in own.fills]
    for t in own.texts:
        base, up = a @ t.base, a @ np.array([-t.base[1], t.base[0], 0.0])
        along, high = np.hypot(*base), np.hypot(*up)
        if along > 1e-12:
            out.texts.append(t._replace(point=tuple(a @ t.point + o), base=tuple(base / along), height=t.height * high, descent=t.descent * high,
                                        width=t.width * along, total=t.total * high))
    for block, mm in own.blocks:
        _place(link, symbols, fonts, block, m @ mm, out, depth + 1)


def _symbol(link, fonts, sym):
    """The _Parts of a symbol's saved graphics, in its own coordinates; None without any."""
    from ..core import objgraph
    from ..elements import savedgraphics as sg
    g = link.graph(sym, keep=False)
    if g is None:
        return None
    out, lines, styles = _Parts(), [], []
    for i, o in enumerate(g.objects):
        f = o.fields
        info = f.get("m_GInfo") or {}
        if info.get("m_flags", 0) & sg.GINFO_NOT_PRINTED:
            continue
        style = objgraph.ref(info.get("m_categoryId")) or -1
        points = None
        if o.name in ("GLine", "GArc", "GEllipse"):
            points = sg._curve_points(o.name, f)
        elif o.name == "GPolyLine":
            points = np.asarray(f["m_coord"], dtype=float).reshape(-1, 3)
            if f.get("m_bFilled") and len(points) > 2:
                out.fills.append(([points], style))
        elif o.name == "GNurbSpline":
            points = _spline(f)
        elif o.name == "GText":
            text = _text(f, fonts, style)
            if text is not None:
                out.texts.append(text)
        elif o.name == "Geometry":
            _faces(link, g, i, sym, out, lines, styles)
        elif o.name == "GInstance":
            j = g.target(i, f["m_instanceInfo"])
            if j is not None:
                inst = g.objects[j].fields
                out.blocks.append((objgraph.ref(inst["m_symbolId"]), sg._matrix(inst["m_Trf"])))
        if points is not None and len(points) > 1:
            lines.append(points)
            styles.append(style)
    if lines:
        out.points, out.counts = [np.concatenate(lines)], [np.array([len(p) for p in lines], np.int64)]
        out.styles = [np.array(styles, np.int64)]
    return out


def _text(f, fonts, style):
    from ..core import objgraph
    lines = tuple(t.get("m_text", "") for t in f.get("m_textFragments") or [])
    if not any(s.strip() for s in lines) or not f["m_height"] > 0:
        return None
    return Text(lines, tuple(f["m_point"]), tuple(f["m_baseVec"]), f["m_textAlign"], f["m_height"], f["m_descent"], f["m_width"],
                max(f.get("m_multiLineHeight") or 0.0, f["m_height"]),
                (fonts.get(objgraph.ref(f.get("m_fontId")), "Arial"), bool(f.get("m_bBold")), bool(f.get("m_bItalic"))), style)


def _faces(link, g, gi, sym, out, lines, styles):
    """A Geometry's faces: filled in `out`, or their hatching added to `lines`."""
    import shapely

    from ..core import objgraph
    from ..elements import patterns
    from ..elements import savedgraphics as sg
    surfaces = {}
    for fi in sg._faces(g, gi):
        f = g.objects[fi].fields
        try:
            surf = sg._surface(g, fi, surfaces)
            rings = sg._face_rings(g, fi, surf, surfaces)
        except (ValueError, KeyError, IndexError, ZeroDivisionError):
            continue
        filling = g.target(fi, f["m_pGFilling"]) if f.get("m_pGFilling") is not None else None
        if not rings or surf.kind != "Plane" or filling is None:
            continue
        style = objgraph.ref(f["m_GInfo"]["m_categoryId"]) or -1
        data = g.target(filling, g.objects[filling].fields["m_data"])
        if data is None:
            out.fills.append(([surf.eval(np.asarray(r, dtype=float)) for r in rings], style))
            continue
        grids = [g.objects[k].fields for p in g.objects[data].fields.get("m_fillGrids") or [] if (k := g.target(data, p)) is not None]
        grids = [patterns.Grid(q["m_angle"], tuple(q["m_origin"]), *q["m_deltas"][:2], tuple(q.get("m_segs") or ())) for q in grids]
        area = shapely.Polygon()
        for r in rings:  # a ring within another is a hole
            area = area.symmetric_difference(shapely.make_valid(shapely.Polygon(r)))
        dashes, _dots = patterns.hatch(area, grids)
        if dashes:
            lines += list(surf.eval(np.asarray(dashes, dtype=float).reshape(-1, 2)).reshape(-1, 2, 3))
            styles += [style] * len(dashes)


def _spline(f, per_span=8):
    """Points along a GNurbSpline, `per_span` to each of its knot spans (de Boor's rule)."""
    ctrl = np.array([(*p["m_Point"], p.get("m_w", 1.0)) for p in f["m_ctrlPoints"]], dtype=float)
    knots, k = np.asarray(f["m_Knots"], dtype=float), f["m_Degree"]
    if k < 1 or len(ctrl) <= k or len(knots) != len(ctrl) + k + 1:
        return None
    ctrl[:, :3] *= ctrl[:, 3:]
    spans = np.unique(knots[k:len(ctrl) + 1])
    if len(spans) < 2:
        return None
    t = np.concatenate([np.linspace(a, b, per_span, endpoint=False) for a, b in zip(spans, spans[1:])] + [spans[-1:]])
    at = np.clip(np.searchsorted(knots, t, side="right") - 1, k, len(ctrl) - 1)
    d = ctrl[at[:, None] + np.arange(-k, 1)]
    for r in range(1, k + 1):
        for j in range(k, r - 1, -1):
            lo, hi = knots[at + j - k], knots[at + 1 + j - r]
            w = ((t - lo) / np.where(hi > lo, hi - lo, 1.0))[:, None]
            d[:, j] = (1 - w) * d[:, j - 1] + w * d[:, j]
    return d[:, k, :3] / d[:, k, 3:]
