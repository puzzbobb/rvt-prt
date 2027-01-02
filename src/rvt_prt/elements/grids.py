"""Grids (datum planes) and how plan views draw them, from the records' object graphs.

Grid: m_text (its name, "1", "B.1"), m_attrId (its GridAttributes) and its Plane: m_origin,
m_xVec, m_yVec and m_Envelope's corners ([u min, v min], [u max, v max]). One axis is vertical,
the other runs along the grid. The bubble end is the end furthest against t = z x (x x y) (as
Revit prints Snowdon's 15 grids; GridAttributes.m_bubbleAtEnd1 / End2 name ends of the grid's
own curve, which on the angled grid 9 runs against the plane's axis: open).

A view where a grid's ends were dragged (2D extents) holds an ExtentElem (m_dbViewId: the view)
whose m_idExtents pair each datum with a DatumPlaneRec: m_bubbleEnd and m_freeEnd its ends in the
view, m_bubbleEnd3d and m_freeEnd3d its model ends, as distances along the grid's plane axis
(the model ends are the Plane's envelope bounds, of one sign or the other). An end the view has
not moved reads 0.0; m_endBubbleOverrides bit 0x20 marks the bubble end moved, 0x10 the other
(71 of the 72 records of Snowdon HVAC and that model, the 72nd with neither bit holds both ends). A 156 MB MEP model's
site plan pulls its grid 01's bubble end 20.3 ft in (174.4 against 194.7), and Revit's print of
it draws the heads there, not at the model ends. A view without one draws the model ends.

Drawn from the grid's type (GridAttributes, see GridType): the line stops at the extents, or,
where a scope box sets them (parameter -1012201, the datum's Scope Box), runs the type's
m_endSegmentsLength (paper) past both: Snowdon's 15 grids have a scope box and print 72 pt past
each end, an MEP model's 16 have none and print to their ends (of 268 free ends inside their
crops, 237 within 0.5 pt). Either is clipped to each plan viewport's crop grown by that length; the head symbol (m_familyTagId) at the bubble end, sized by the extent of its saved
graphics, with the name in its label's text type; the centre segment in the projection style of
m_categoryForCenterSegment (pen and line pattern). The head is drawn from its family's own
curves (families.py), a circle sized by the symbol's extents when the family has none.
"""
import functools
import math
from dataclasses import dataclass


SCOPE_BOX = -1012201  # DATUM_VOLUME_OF_INTEREST


@dataclass
class Grid:
    element_id: int
    name: str
    start: tuple  # (x, y) model feet, the bubble end, stored extent
    end: tuple
    type_id: int | None = None  # Grid.m_attrId: its GridAttributes
    in_views: dict | None = None  # {view id: (bubble end, other end)} where a view moves its ends
    boxed: bool = False  # a scope box sets its extents


@dataclass
class GridType:
    """GridAttributes: m_endSegmentsLength (paper feet: how far the line may run past a
    crop, and a scope box's grid past its extents, Snowdon's "M Grid" 1/12), m_familyTagId (the head symbol), and the head symbol's
    extents (its bubble's half size, paper feet) and label (its text type's font, size in feet, style and
    width factor, its place about the head's origin in paper feet, and its m_flags); its line
    pattern (dashes) and pen number decoded from m_categoryForCenterSegment -> GStyleElem."""
    end_length: float
    head_id: int | None
    head_half: tuple | None = None  # (half width, half height)
    font: str = "Arial"
    size_ft: float | None = None
    bold: bool = False
    italic: bool = False
    width_factor: float = 1.0
    label_at: tuple = (0.0, 0.0)
    label_flags: int = 0x480  # centred both ways, as the heads seen are
    head_curves: list | None = None  # the head family's curves (paper feet about the symbol origin)
    dashes: tuple | None = None  # its line pattern (dash, gap, ... points), None when solid
    pen: int = 1  # the line's annotation pen
    head_pen: int = 1  # the head's: its family's category's (Grid Heads)


def _ends(plane):
    """(bubble end, other end) (x, y) model feet of a grid's Plane fields."""
    o, u, w = plane["m_origin"], plane["m_xVec"], plane["m_yVec"]
    (u0, v0), (u1, v1) = plane["m_Envelope"]["m_corners"]
    if abs(u[2]) > 0.999 and abs(w[2]) < 1e-6:
        along, lo, hi = w, v0, v1
    elif abs(w[2]) > 0.999 and abs(u[2]) < 1e-6:
        along, lo, hi = u, u0, u1
    else:
        return None
    n = (u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0])
    t = (-n[1], n[0])  # z x n, in plan
    p0 = (o[0] + lo * along[0], o[1] + lo * along[1])
    p1 = (o[0] + hi * along[0], o[1] + hi * along[1])
    if p0[0] * t[0] + p0[1] * t[1] > p1[0] * t[0] + p1[1] * t[1]:
        p0, p1 = p1, p0
    return p0, p1


MODULES = ("grids", "objgraph", "registry", "pens", "savedgraphics", "views", "families", "titleblock")


def _disk(name, fn):
    @functools.cache
    def wrapper(rf, path):
        from ..core import diskcache
        return diskcache.cached(path, name, MODULES, lambda: fn(rf, path))
    wrapper.__doc__ = fn.__doc__
    return wrapper


def _view_end(plane, rec):
    """(bubble end, other end) (x, y) of a DatumPlaneRec's ends in its view, by its grid's Plane;
    None when its model ends are not the plane's envelope bounds (then the axis is not known)."""
    o, u, w = plane["m_origin"], plane["m_xVec"], plane["m_yVec"]
    (u0, v0), (u1, v1) = plane["m_Envelope"]["m_corners"]
    along, lo, hi = (w, v0, v1) if abs(u[2]) > 0.999 else (u, u0, u1)
    b3, f3 = rec.get("m_bubbleEnd3d"), rec.get("m_freeEnd3d")
    flags = rec.get("m_endBubbleOverrides") or 0
    if None in (b3, f3) or not flags & 0x30:
        return None
    b = rec.get("m_bubbleEnd") if flags & 0x20 else b3
    f = rec.get("m_freeEnd") if flags & 0x10 else f3
    if b is None or f is None:
        return None
    tol = 1e-3 * max(1.0, abs(hi - lo))
    for sign in (1.0, -1.0):
        if abs(min(sign * b3, sign * f3) - lo) < tol and abs(max(sign * b3, sign * f3) - hi) < tol:
            at = lambda s, sign=sign: (o[0] + sign * s * along[0], o[1] + sign * s * along[1])
            return at(b), at(f)
    return None


def _boxed(graph):
    """Whether a datum's record names a scope box (its Scope Box parameter, an element id)."""
    from ..core import objgraph
    return any((objgraph.ref(e.get("m_value")) or -1) > 0 for o in graph.objects if o.name == "ParamValueSetElementId"
               for e in o.fields.get("m_paramSet") or [] if e["m_paramId"]["m_id"]["m_id64"] == SCOPE_BOX)


def _read(rf, path):
    from ..core import objgraph
    planes, out = {}, []
    for eid, g in objgraph.elements(path, ("Grid",)):
        f = g.objects[0].fields
        plane = next((o.fields for o in g.objects if o.name == "Plane"), None)
        ends = _ends(plane) if plane else None
        if f.get("m_text") and ends:
            out.append(Grid(eid, f["m_text"], *ends, objgraph.ref(f.get("m_attrId")), boxed=_boxed(g)))
            planes[eid] = plane
    moved = {}
    for _eid, g in objgraph.elements(path, ("ExtentElem",)):
        f = g.objects[0].fields
        view = objgraph.ref(f.get("m_dbViewId"))
        for e in f.get("m_idExtents") or []:
            datum = objgraph.ref(e.get("first"))
            j = g.target(0, (e.get("second") or {}).get("m_oExtentData"))
            if datum in planes and j is not None and g.objects[j].name == "DatumPlaneRec":
                ends = _view_end(planes[datum], g.objects[j].fields)
                if ends:
                    moved.setdefault(datum, {})[view] = ends
    for grid in out:
        views = moved.get(grid.element_id)
        if views:  # each in the grid's own order: its bubble end first
            s = grid.start
            grid.in_views = {vid: (p, q) if math.dist(p, s) <= math.dist(q, s) else (q, p) for vid, (p, q) in views.items()}
    return out


read = _disk("grids_read", _read)


def _grid_types(rf, path):
    """{GridAttributes id: GridType}."""
    from . import families, titleblock
    from ..core import objgraph
    from ..model import pens
    fonts = titleblock.text_types(path)
    projection = {cat: sid for sid, (cat, kind) in pens.style_categories(str(path)).items() if kind == pens.PROJECTION}
    dashes, style_pens = pens.style_dashes(str(path)), pens.style_pens(str(path))
    symbols = {eid: g for eid, g in objgraph.elements(path, ("FamilySymbol",))}
    out = {}
    for eid, g in objgraph.elements(path, ("GridAttributes",)):
        f = g.objects[0].fields
        head = objgraph.ref(f.get("m_familyTagId"))
        t = GridType(f.get("m_endSegmentsLength") or 0.0, head)
        # a continuous line (m_centerSegmentStyle 0) is all in the type's own style; the centre's own
        # is a custom centre's (2), whose ends are not drawn apart yet
        own = objgraph.ref((f.get("m_lineAndTextAttr") or {}).get("m_categoryId"))
        style = projection.get(own if f.get("m_centerSegmentStyle") == 0 else objgraph.ref(f.get("m_categoryForCenterSegment")))
        if style is None or style not in dashes and f.get("m_centerSegmentStyle") != 0:
            style = projection.get(objgraph.ref(f.get("m_leaderCategoryId")), style)
        if style is not None:
            if style in dashes:
                t.dashes = dashes[style]
            if style_pens.get(style):
                t.pen = style_pens[style]
        if head in symbols:
            t.head_half = _extents(path, head)
            label = next((o.fields for o in symbols[head].objects if o.name == "TagNoteData"), None)
            typed = fonts.get(objgraph.ref(label.get("m_attrId"))) if label else None
            if typed:
                t.font, t.size_ft, t.bold, t.italic, t.width_factor = typed[:5]
                t.label_at, t.label_flags = tuple(label["m_orig"][:2]), label["m_flags"] & 0xFFFF
            fam = objgraph.ref(symbols[head].objects[0].fields.get("m_familyId"))
            docs = families.documents(path)
            if fam in docs:
                t.head_pen = pens.category_pens(str(path)).get(docs[fam].category, {}).get(pens.PROJECTION) or t.pen
                t.head_curves = [cv.points for cv in docs[fam].curves]
        out[eid] = t
    return out


grid_types = _disk("grid_types", _grid_types)


def _extents(path, symbol_id):
    """(half width, half height) paper feet of a family symbol's saved graphics' curves."""
    from . import savedgraphics
    try:
        prims = savedgraphics.Link(path).primitives(symbol_id)
    except (ValueError, KeyError, IndexError):
        return None
    xs = [q[0] for pr in prims if pr.kind == "curve" for c in pr.points for q in c]
    ys = [q[1] for pr in prims if pr.kind == "curve" for c in pr.points for q in c]
    return ((max(xs) - min(xs)) / 2, (max(ys) - min(ys)) / 2) if xs else None


def _plan_view_ids(rf, path):
    from ..core import objgraph
    return frozenset(eid for eid, _g in objgraph.elements(path, ("DBViewPlan",)))


plan_view_ids = _disk("plan_view_ids", _plan_view_ids)
