"""Dimensions placed by a person: linear strings, radii and angles, from the object graph (channel 102).

LinearDimString and RadialDim keep no drawn graphics, so what Revit prints is made from the record
and its type, as measured on 12 dimensions of an MEP model that Revit had exported to DXF:

- m_flags: 0x10 marks the dimensions Revit makes itself in a sketch, and those with 0x40 are not
  printed either (Snowdon HVAC's two parking plans hold 28 of the first and Revit's PDF of them
  none; the MEP model's sheets hold 3 of the second, none printed). Nor is one that measures a
  sketch's lines, a filled region's say, which exist only while the sketch is edited (6, none
  printed). Every other dimension was.
- GLine m_origin, m_dirVec: the dimension line; m_refPnts, one a witness, on the element measured;
  m_ArrSegInfo, one a segment: m_lockedValue (the length, feet), m_origin (the text, on the line)
  and m_offset (how far the text was moved: along the line and up from it, model feet).
- DimSegValueTextFields, one a segment where any is set: m_valueOverride in place of the value,
  m_prefix, m_suffix, m_above, m_below.
- m_witnessRefs: m_gapToElt (a witness line starts so far from its element) or, with
  m_useDistToDimLn, m_gapToDim (it starts so far from the dimension line, at any distance);
  m_oldRefSegEnds, the ends of the element's own line, which the dimension line may cross.
- RadialDim's GArc m_center and m_refPnts' point on the arc.
- DimensionStyle: lengths in its ParamValueSetDouble (paper feet, see below), the pens' categories
  (LineAndTextAttr m_categoryId, m_tickCategoryId), the font (FontElem), the tick (LeaderStyle
  m_tickType, m_arrowFilled) and the unit format (m_oLinFormatOptions, or the project's).

- AngularDim: GArc m_center and m_radius, its plane's axes; m_refPnts the arc's two ends; m_origin on
  the side of them it measures. The angle between the ends is m_lockedValue, and the text half-way,
  in 47 of the 50 of Snowdon Structural and Architectural; the ends of the other 3 are out of date
  and they are left out. Its lines, ticks and text are drawn by the linear ones' rules: no
  reference shows an angular one.

Arc length dimensions and spot elevations are not read: no reference shows one.
"""
import functools
import math
from dataclasses import dataclass, field

import numpy as np

from ..core import objgraph

MODULES = ("dimensions", "objgraph", "registry", "fills", "annotations", "units", "titleblock")

SKETCH, UNPRINTED = 0x10, 0x40  # Dimension.m_flags
# DimensionStyle's lengths, by built-in parameter, each measured in Revit's DXF
WITNESS_EXTENSION = -1006404  # past the dimension line
LINE_EXTENSION = -1006431  # the dimension line past its end witnesses
TEXT_OFFSET = -1006401  # the text from the line
CENTRE_MARK = -1006407  # the side of the square a radius's centre mark crosses
WIDTH_FACTOR = -1006327  # TEXT_WIDTH_SCALE, as a text type's
TICK_SIZE = -1006414  # LeaderStyle
TICK_ANGLE = -1006426
DIAGONAL, ARROW = 0, 8  # LeaderStyle.m_tickType
ARC_STEP = 0.05  # radians between the points of an angle's arc


@dataclass
class Style:
    family: str = "Arial"
    size_pt: float = 9.5
    bold: bool = False
    italic: bool = False
    width_factor: float = 1.0
    line_category: int | None = None
    tick_category: int | None = None
    tick_type: int | None = None  # None: no tick
    tick_size: float = 0.0  # paper feet, as every length here
    tick_angle: float = 0.0
    tick_filled: bool = False
    witness_extension: float = 0.0
    line_extension: float = 0.0
    text_offset: float = 0.0
    centre_mark: float = 0.0  # 0: none


@dataclass
class Witness:
    at: tuple  # on the dimension line, model feet
    ref: tuple  # on the element
    gap: float  # paper feet from the element, or with `fixed` the line's length
    fixed: bool
    crosses: bool  # the dimension line crosses the element's own line


@dataclass
class Text:
    at: tuple  # model feet, on the line
    offset: tuple  # model feet: along the line, up from it
    value: str
    above: str = ""
    below: str = ""


@dataclass
class Dimension:
    element_id: int
    owner_view: int
    style: Style
    ends: tuple  # the dimension line's: the first and last witness, or a radius's centre and arc point
    radial: bool = False
    witnesses: list = field(default_factory=list)
    texts: list = field(default_factory=list)
    arc: list = field(default_factory=list)  # an angle's line: points from end to end, model feet
    centre: tuple | None = None  # the arc's


def _doubles(g):
    """{built-in parameter: value}; objgraph.ref reads no negative id."""
    return {p["m_paramId"]["m_id"]["m_id64"]: p["m_value"]
            for o in g.objects if o.name == "ParamValueSetDouble" for p in o.fields.get("m_paramSet", ())}


def _follow(g, ptr):
    k = g.target(0, ptr) if ptr is not None else None
    return g.objects[k].fields if k is not None else {}


def _style(path, eid, formats):
    """(Style, its value formatter) of a DimensionStyle, None where it is not one."""
    from ..model import units
    from .annotations import CAP_HEIGHT
    bodies, decoder = objgraph.channel_bodies(path, 102), objgraph.decoder(path)
    if eid not in bodies:
        return None
    g = decoder.graph(bodies[eid])
    f = g.objects[0].fields
    if g.objects[0].name != "DimensionStyle":
        return None
    p = _doubles(g)
    attr = _follow(g, f.get("m_pLineAndTextAttr"))
    s = Style(bold=bool(attr.get("m_bBold")), italic=bool(attr.get("m_bItalic")), width_factor=p.get(WIDTH_FACTOR) or 1.0,
              line_category=objgraph.ref(attr.get("m_categoryId")), tick_category=objgraph.ref(f.get("m_tickCategoryId")),
              witness_extension=p.get(WITNESS_EXTENSION, 0.0), line_extension=p.get(LINE_EXTENSION, 0.0),
              text_offset=p.get(TEXT_OFFSET, 0.0), centre_mark=p.get(CENTRE_MARK, 0.0) if f.get("m_arcCenterMark") else 0.0)
    font = objgraph.ref(attr.get("m_fontId"))
    if font in bodies:
        for o in decoder.graph(bodies[font]).objects:
            if o.name == "Font" and o.fields.get("m_size"):  # the cap height, as a text type's (annotations.text_notes)
                s.family = o.fields.get("m_name") or s.family
                s.size_pt = round(o.fields["m_size"] * 864 / CAP_HEIGHT * 2) / 2
    tick = objgraph.ref(f.get("m_arrowHeadStyleId"))
    if tick in bodies:
        t = decoder.graph(bodies[tick])
        q = _doubles(t)
        s.tick_type, s.tick_filled = t.objects[0].fields.get("m_tickType"), bool(t.objects[0].fields.get("m_arrowFilled"))
        s.tick_size, s.tick_angle = q.get(TICK_SIZE, 0.0), q.get(TICK_ANGLE, 0.0)
    own = _follow(g, f.get("m_oLinFormatOptions"))
    fmt = units.format_options(own) if own and not own.get("m_bUseDefault") else formats.get("autodesk.spec.aec:length")
    no_zero, tight = bool(own.get("m_bSuppressLeadingZeros")), bool(own.get("m_bSuppressSpaces") or f.get("m_suppressSpaces"))
    prefix = (f.get("m_radiusDiameterPrefixText") or "") if f.get("m_radiusPrefix") else ""

    angle = _follow(g, f.get("m_oAngFormatOptions"))
    angles = units.format_options(angle) if angle and not angle.get("m_bUseDefault") else formats.get("autodesk.spec.aec:angle")

    def text(value, kind):
        if kind == "AngularDim":
            return units.format_number(value, angles, bool(angle.get("m_bSuppressTrailingZeros")))
        shown = units.format_number(value, fmt, bool(own.get("m_bSuppressTrailingZeros")))
        if fmt and fmt[0] == units.FEET_INCHES:
            shown = units.feet_inches(value, fmt[2], no_zero, tight)
        return (prefix if kind == "RadialDim" else "") + shown
    return s, text


def _texts(g, value_text):
    f = g.objects[0].fields
    typed = [o.fields for o in g.objects if o.name == "DimSegValueTextFields"]
    segs = f.get("m_ArrSegInfo") or []
    out = []
    for k, seg in enumerate(segs):
        own = typed[k] if len(typed) == len(segs) else {}
        shown = own.get("m_valueOverride") or value_text(seg.get("m_lockedValue") or 0.0, g.objects[0].name)
        shown = " ".join(x for x in (own.get("m_prefix"), shown, own.get("m_suffix")) if x)
        # a typed text can end in a left-to-right mark, which prints nothing
        clean = [t.replace("\u200e", "").replace("\u200f", "").strip() for t in (shown, own.get("m_above") or "", own.get("m_below") or "")]
        out.append(Text(tuple(seg["m_origin"]), tuple((seg.get("m_offset") or (0.0, 0.0))[:2]), *clean))
    return out


def _witnesses(f, origin, along):
    """The linear string's Witness list, None where its references do not pair with its points."""
    refs, points = f.get("m_witnessRefs") or [], f.get("m_refPnts") or []
    if len(refs) != len(points) or len(points) != len(f.get("m_ArrSegInfo") or []) + 1:
        return None
    up = np.cross(f["m_planeNormal"], along)
    out = []
    for r, p in zip(refs, points):
        p = np.array(p)
        ends = [float((np.array(e) - origin) @ up) for e in r.get("m_oldRefSegEnds") or ()]
        fixed = bool(r.get("m_useDistToDimLn"))
        out.append(Witness(tuple(origin + along * ((p - origin) @ along)), tuple(p),
                           (r.get("m_gapToDim") if fixed else r.get("m_gapToElt")) or 0.0, fixed,
                           bool(ends) and min(ends) <= 0 <= max(ends)))
    return out


def _angle(d, f, arc):
    """Fills in an AngularDim's arc and witnesses; False where its points do not give its value."""
    refs, points, segs = f.get("m_witnessRefs") or [], f.get("m_refPnts") or [], f.get("m_ArrSegInfo") or []
    if len(refs) != 2 or len(points) != 2 or len(segs) != 1:
        return False
    centre, x, y, r = np.array(arc["m_center"]), np.array(arc["m_xVec"]), np.array(arc["m_yVec"]), arc["m_radius"]
    turn = lambda p: math.atan2((np.array(p) - centre) @ y, (np.array(p) - centre) @ x) % (2 * math.pi)
    lo, hi = sorted(turn(p) for p in points)
    if not lo <= turn(f["m_origin"]) <= hi:  # it measures the other way round
        lo, hi = hi, lo + 2 * math.pi
    if abs((hi - lo) - (segs[0].get("m_lockedValue") or 0.0)) > 1e-3 or r <= 0:
        return False
    at = lambda t, radius=r: tuple(centre + radius * (math.cos(t) * x + math.sin(t) * y))
    d.centre = tuple(centre)
    d.arc = [at(t) for t in np.linspace(lo, hi, max(2, math.ceil((hi - lo) / ARC_STEP) + 1))]
    d.ends = (d.arc[0], d.arc[-1])
    for w, p in zip(refs, points):
        t = turn(p)
        out = np.array(at(t, 1.0)) - centre
        reach = [float((np.array(e) - centre) @ out) for e in w.get("m_oldRefSegEnds") or ()] or [r]
        fixed, crosses = bool(w.get("m_useDistToDimLn")), min(reach) <= r <= max(reach)
        d.witnesses.append(Witness(at(t), at(t, 0.0 if crosses else min(reach, key=lambda q: abs(q - r))),
                                   (w.get("m_gapToDim") if fixed else w.get("m_gapToElt")) or 0.0, fixed, crosses))
    return True


def measures_sketch(ids, sketched):
    """True where every element a dimension measures is a sketch's line."""
    return bool(ids) and all(i in sketched for i in ids)


def _read(rf, path):
    from ..model import units
    from . import fills
    sketched = {c for c, (_style_id, sketch) in fills.curve_info(rf, path).items() if sketch not in (None, -1)}
    formats = units.project_formats(path)
    styles = {}
    out = []
    for eid, g in objgraph.elements(path, ("LinearDimString", "RadialDim", "AngularDim")):
        f = g.objects[0].fields
        if (f.get("m_flags") or 0) & (SKETCH | UNPRINTED) or not f.get("m_refPnts"):
            continue
        refs = [objgraph.ref(o.fields["m_geomRef"]["m_elemId"]) for o in g.objects if "m_geomRef" in o.fields]
        if measures_sketch(refs, sketched):
            continue
        sid = objgraph.ref(f.get("m_styleSymbolId"))
        if sid not in styles:
            styles[sid] = _style(path, sid, formats)
        if styles[sid] is None:
            continue
        style, value_text = styles[sid]
        radial = g.objects[0].name == "RadialDim"
        d = Dimension(eid, objgraph.ref(f.get("m_ownerDBViewId")), style, (), radial)
        curve = next((o.fields for o in g.objects if o.name == ("GLine" if g.objects[0].name == "LinearDimString" else "GArc")), None)
        if curve is None:
            continue
        if radial:
            d.ends = (tuple(curve["m_center"]), tuple(f["m_refPnts"][0]))
        elif g.objects[0].name == "AngularDim":
            if not _angle(d, f, curve):
                continue
        else:
            origin, along = np.array(curve["m_origin"]), np.array(curve["m_dirVec"])
            d.witnesses = _witnesses(f, origin, along)
            if not d.witnesses:
                continue
            order = sorted(d.witnesses, key=lambda w: float((np.array(w.at) - origin) @ along))
            d.ends = (order[0].at, order[-1].at)
        d.texts = _texts(g, value_text)
        out.append(d)
    return out


@functools.cache
def read(rf, path):
    """Every Dimension of the model that Revit prints, kept on disk."""
    from ..core import diskcache
    return diskcache.cached(path, "dimensions", MODULES, lambda: _read(rf, path))
