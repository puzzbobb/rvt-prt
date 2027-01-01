"""Plan footprints of model elements, for drawing inside plan viewports.

Elements, their categories and boxes come from the headers of their saved graphics
(gelements.py), their systems from their connectors (systems.element_systems). A duct's or
pipe's footprint is its location line (RbsCurveDriver.m_pCrv, curve_drivers) widened to its
width (RbsCurve m_dWidthOrDiameter). Every other element, and one with no line, is its box.

A plan shows what lies in its view range (views.View.view_range); one without a decoded range,
from its level to the next level above (render.band).
"""
import math
from dataclasses import dataclass

from shapely.geometry import LineString, Polygon, box

from ..elements import gelements
from ..model import systems

# the categories drawn as footprints (BuiltInCategory id: the class name Footprint carries); flex
# ducts are drawn from their own curves (flex_footprints)
DRAWN = {-2008000: "Duct", -2008010: "DuctFitting", -2008013: "DuctTerminal", -2001140: "MechanicalEquipment",
         -2008044: "Pipe", -2008049: "PipeFitting", -2001160: "PlumbingFixture",
         -2000080: "Furniture", -2000151: "GenericModel"}


@dataclass
class Footprint:
    element_id: int
    class_name: str
    system: str
    zmin: float
    zmax: float
    shape: Polygon
    axis: LineString | None = None  # a duct's centreline
    path3d: list | None = None  # 3D points along a duct's centreline (model feet)
    box3d: tuple | None = None  # (lo xyz, hi xyz) record box
    width: float = 0.0  # a duct's width or diameter (feet)
    rgb: tuple | None = None  # the line colour of its system type (systems.py), None when unset
    saved: bool = False  # drawn in plans from its saved graphics (the host's model geometry), not as a box
    option: int | None = None  # its design option (options.source_options), None in none
    workset: int | None = None  # its workset (worksets.source_worksets), None when not workshared
    symbol: int | None = None  # an upright rectangular duct's rise/drop symbol (systems.riser_symbol_of_system)
    joined: tuple = ()  # an upright duct's: the ids of the elements its connectors join


MODULES = ("model2d", "gelements", "systems", "annotations", "pens", "objgraph", "registry", "container")


def footprints(rf, path):
    """[Footprint] of the file's MEP elements and furniture, disk-cached against the decoders' source."""
    from ..core import diskcache
    return diskcache.cached(path, "footprints", MODULES, lambda: _footprints(rf, path))


def _footprints(rf, path):
    from ..elements import annotations
    from ..core import objgraph
    heads = gelements.read(path)
    # types have saved graphics too, in the family's coordinates: instances only
    dec, bodies = objgraph.decoder(path), objgraph.channel_bodies(path, 102)
    boxes = {eid: (DRAWN[h.category], h.lo, h.hi) for eid, h in heads.items()
             if h.category in DRAWN and h.lo and eid in bodies and objgraph.class_name(dec, bodies[eid]) != "FamilySymbol"}
    sizes = annotations.mep_sizes(path, ("RbsDuctCurve", "RbsFlexDuctCurve", "RbsPipeCurve"))
    element_systems = systems.element_systems(path)
    # duct lines: each duct's location curve (RbsCurveDriver.m_pCrv, a GLine)
    best = {eid: (p0, p1, 0.0) for eid, (p0, p1) in curve_drivers(path).items() if eid in boxes}
    normals, joined = {}, {}
    for eid, g in objgraph.elements(path, ("RbsDuctCurve", "RbsPipeCurve")):
        normals[eid] = g.objects[0].fields.get("m_vNormal")
        joined[eid] = tuple(sorted({objgraph.ref(r["m_id"]) for o in g.objects if o.name == "Connector"
                                    for r in o.fields.get("m_arrRefs") or ()} - {None, eid}))
    out = []
    for eid, (cls, lo, hi) in boxes.items():
        axis, path3d, width, upright = None, None, 0.0, False
        if eid in best:
            p0, p1, _ = best[eid]
            width = sizes[eid][0] if eid in sizes else min(hi[0] - lo[0], hi[1] - lo[1])
            path3d = [p0, p1]
        if eid in best and math.dist(p0[:2], p1[:2]) > UPRIGHT * abs(p0[2] - p1[2]) + 1e-6:
            axis = LineString([p0[:2], p1[:2]])
            shape = axis.buffer(width / 2, cap_style="flat")
        else:
            section = _riser(sizes[eid], normals.get(eid), lo, hi) if eid in best and eid in sizes else None
            upright = section is not None and len(section.exterior.coords) == 5
            shape = section or box(lo[0], lo[1], hi[0], hi[1])
        sid = element_systems.get(eid)
        out.append(Footprint(eid, cls, systems.name_of_system(path, sid) if sid else "", lo[2], hi[2], shape, axis, path3d,
                             (tuple(lo), tuple(hi)), width, systems.colour_of_system(path, sid) if sid else None,
                             symbol=systems.riser_symbol_of_system(path, sid) if sid and upright and cls == "Duct" else None,
                             joined=joined.get(eid, ()) if upright else ()))
    return out + flex_footprints(rf, path, out)


# how far over its height a riser may lean and still be drawn as one: an MEP model has 65 ft ones a
# hair out of plumb, whose lines had made slivers of them; the next steepest duct is at 0.17
UPRIGHT = 0.001


def _riser(size, normal, lo, hi):
    """An upright duct's or pipe's section in plan: a rectangle of its width and height turned by
    its normal (RbsCurve m_vNormal), or a circle, whichever fills its box (lo, hi) as the element
    does; None where neither does. Its box alone stood askew on the sheet wherever the project is
    turned from the model's axes (an MEP model's by 25 degrees)."""
    from shapely.geometry import Point
    cx, cy = (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2
    w, h, _round = size
    fits = []
    length = math.hypot(*normal[:2]) if normal else 0.0
    if h and length > 0.5:
        nx, ny = normal[0] / length, normal[1] / length
        for a, b in ((w / 2, h / 2), (h / 2, w / 2)):  # across the normal, along it
            fits.append(Polygon([(cx - s * a * ny + t * b * nx, cy + s * a * nx + t * b * ny) for s, t in ((1, 1), (-1, 1), (-1, -1), (1, -1))]))
    fits.append(Point(cx, cy).buffer(w / 2))
    want = (lo[0], lo[1], hi[0], hi[1])
    return next((f for f in fits if max(abs(p - q) for p, q in zip(f.bounds, want)) < 0.02), None)


def flex_footprints(rf, path, others):
    """Flex ducts (RbsFlexDuctCurve): diameter from m_dWidthOrDiameter, vertices from m_ptVertex.
    The path is widened to the diameter; the system is that of the nearest other footprint within 1 ft."""
    from shapely.geometry import Point

    from ..core import objgraph
    out = []
    for eid, g in objgraph.elements(path, ("RbsFlexDuctCurve",)):
        root = g.objects[0]
        diam = root.fields.get("m_dWidthOrDiameter")
        pts = root.fields.get("m_ptVertex")
        if not diam or not pts or len(pts) < 2:
            continue
        line = LineString([q[:2] for q in pts])
        system, rgb = "", None
        for end in (Point(pts[0][:2]), Point(pts[-1][:2])):
            near = min(others, key=lambda f: f.shape.distance(end), default=None)
            if near is not None and near.shape.distance(end) < 1.0 and near.system:
                system, rgb = near.system, near.rgb
                break
        zs = [q[2] for q in pts]
        out.append(Footprint(eid, "FlexDuct", system, min(zs) - diam / 2, max(zs) + diam / 2,
                             line.buffer(diam / 2), line, [tuple(q) for q in pts], None, diam, rgb))
    return out


def in_band(fp, bottom, top):
    return fp.zmin < top and fp.zmax >= bottom


CATEGORIES = {name: category for category, name in DRAWN.items()} | {"FlexDuct": -2008020}
# stroke widths (pt) where the file gives a category no pen: what Snowdon HVAC prints at 1:96
WIDTH_PT = {"Duct": 1.3, "DuctFitting": 1.3, "FlexDuct": 1.3}
DEFAULT_WIDTH_PT = 0.86


def width_pt(path, fp, scale):
    """The width an outline prints at in a view of `scale`: its category's projection pen's
    (Object Styles). Snowdon's ducts have pen 5, 1.3 pt at 1:96; an MEP model's pen 1, 0.51 pt,
    which every duct and pipe of its prints has."""
    from ..model import pens
    w = pens.category_width_pt(path, CATEGORIES.get(fp.class_name), pens.PROJECTION, scale) if path else None
    return w or WIDTH_PT.get(fp.class_name, DEFAULT_WIDTH_PT)


# the styles of an upright duct's symbol: rising out of a plan's top, and ending in view
DUCT_RISE, DUCT_DROP = -2008023, -2008022


def riser_mark(fp, right, up, top, reflected):
    """(lines [(p, q)], filled triangle or None, style category) of an upright duct's rise/drop
    symbol in model XY, in a plan whose axes are `right` and `up`; None without one. By its system
    type's m_RiseDropSettings: 2 a cross and 4 one diagonal, in the system's colour (every one of
    Snowdon HVAC's supply and its return and exhaust ducts), 7 the half under the other diagonal
    filled with the rise style's colour (102 of an MEP model's, on all its prints that show one).
    The lines have the rise style's pen where the duct goes on above the view and in a ceiling
    plan (Snowdon: 0.86 pt), the drop style's where its top is seen (0.24)."""
    if fp.symbol not in (2, 4, 7):
        return None
    ring = list(fp.shape.exterior.coords)[:4]
    at = [(x * right[0] + y * right[1], x * up[0] + y * up[1]) for x, y, *_ in ring]
    first = min(range(4), key=lambda i: round(at[i][0] + at[i][1], 6))  # the lower left corner
    ccw = sum(at[i - 1][0] * at[i][1] - at[i][0] * at[i - 1][1] for i in range(4)) > 0
    ll, lr, ur, ul = (tuple(ring[(first + (k if ccw else -k)) % 4][:2]) for k in range(4))
    category = DUCT_RISE if reflected or fp.zmax > top else DUCT_DROP
    if fp.symbol == 7:
        return [], (ul, ll, lr), DUCT_RISE
    return [(ll, ur)] + ([(ul, lr)] if fp.symbol == 2 else []), None, category


def colour(fp):
    """The system type's line colour (systems.py); a dark grey where the system sets none."""
    return fp.rgb or (0.15, 0.15, 0.15)


def curve_drivers(path):
    """{element id: (p0, p1)} of MEP curves' location lines: RbsCurveDriver.m_pCrv -> GLine
    (m_endParams, m_origin, m_dirVec), model feet."""
    from ..core import objgraph
    out = {}
    for eid, g in objgraph.elements(path, ("Rbs*",)):
        for i, o in enumerate(g.objects):
            if o.name != "RbsCurveDriver":
                continue
            j = g.target(i, o.fields.get("m_pCrv"))
            if j is not None and g.objects[j].name == "GLine":
                f = g.objects[j].fields
                (t0, t1), org, d = f["m_endParams"], f["m_origin"], f["m_dirVec"]
                out[eid] = (tuple(org[k] + t0 * d[k] for k in range(3)), tuple(org[k] + t1 * d[k] for k in range(3)))
            break
    return out

