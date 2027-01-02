"""Loaded families' own documents, embedded in the project's partitions, and their plan geometry.

Decoded (oracle/test02, Snowdon HVAC 2025):
- A loaded family's document is a keyed group of the file's partitions (objgraph.embedded_bodies):
  its elements (curves, dimensions, labels, views, its own Family) framed as the project's
  records, under a content key.
- The project's Family (and a family a document nests) holds a FamilyDocument whose
  m_contentDocGUID is that key. The document's own Family is its Family with no m_famId and no
  FamilyDocument; the document also holds system families of its own (view heads: "Level Head -
  Upgrade"), whose m_famId is the document's Family.
- The document's own Family lists its members in an ElementIdIndexPairSet (element id, index).
- A CurveElem's geometry: CurveElemDriver.m_pCrv, a GLine (m_endParams, m_origin, m_dirVec), a
  GArc (m_endParams, m_center, m_xVec, m_yVec, m_radius) or a GEllipse (m_xLen, m_yLen); one
  whose m_GInfo.m_flags lacks 0x1000000 is unbound, a full turn.
- Several project families can share one document (Snowdon's Structural link: the bar joist
  sizes T9, 14, 17 ...): the name is the referencing Family's.
"""
import dataclasses
import functools
import math
from dataclasses import dataclass, field

from ..core import memory, objgraph


@dataclass
class FamilyDoc:
    family_id: int  # the document's own Family element
    name: str
    members: set  # the document's elements (its own Family's member list)
    category: int | None = None  # the family's BuiltInCategory (Family.m_categoryId)
    curves: list = field(default_factory=list)  # [Curve]
    fills: list = field(default_factory=list)  # [(FilledRegion id, [ring [points]], colour)]: masks and solid regions (_fills)


@dataclass
class FamilyText:
    """A text note or tag note inside a family document (family feet, paper units)."""
    origin: tuple
    up: tuple
    base: tuple
    lines: list  # [(text, bold, italic, indent, first indent)]
    size_pt: float
    family: str
    flags: int  # m_flags: 0x40/0x80/0x100 left/centre/right, 0x200/0x400/0x800 top/middle/bottom
    align: str | None
    boxed: bool = False  # the note type shows a border (TextElementAttributes.m_textBoxVisibility)
    param: int | None = None  # a label's parameter (TagNote m_paramDataFormattingArr m_paramId); None for a text note
    element_id: int | None = None  # its element in the family document (visibility looks it up)
    colour: tuple | None = None  # its type's Color (titleblock.type_colour), None for black
    width_factor: float = 1.0  # its type's Width Factor (titleblock.TEXT_WIDTH_SCALE): its text squeezed to it
    width_ft: float | None = None  # its box's, which its lines wrap at
    parts: list = field(default_factory=list)  # a label's [titleblock.LabelPart], where it shows more than one parameter
    readable: bool = False  # its family's "Keep text readable" (Family m_keepTextReadable): never upside down or reading down


@dataclass
class Curve:
    element_id: int
    points: list  # family coordinates (feet), sampled for arcs
    style: int | None = None  # its line style (m_GInfo.m_categoryId, a GStyleElem)


class Styled(list):
    """A curve's points (family feet) with its line style, as an annotation family's curves are
    handed to the renderer (_visible_curves); a plain list draws in the default style. A `fill`,
    (r, g, b), makes it a region's closed rings (`rings`, even-odd: the inner ones holes) filled in
    it, not stroked: a masking region white, a solid filled region its type's colour (_fills)."""
    style = None
    fill = None
    rings = ()


PROJECT_CLASSES = ("Family", "FamilySymbol", "FamilyInstance", "TagNoteAttributes", "TextNoteAttributes",
                   "ElementGroupType", "ParamElemFamily", "ParamElemShared", "NestedFamSymRefElem")


class Records(dict):
    """{element id: record body} of the file's element records (channel 102): its family
    documents' and, of the project's, the families, types, instances, note types, group types
    and views (PROJECT_CLASSES, DBView*), with each record's class and decoded graph; `.docs`
    the documents, {content key: {element id: record body}}."""

    def __init__(self, path):
        super().__init__()
        self.dec = objgraph.decoder(path)
        self.docs = objgraph.embedded_bodies(path)
        for d in self.docs.values():
            self.update(d)
        self.project = {}
        for eid, b in objgraph.channel_bodies(path, 102).items():
            c = objgraph.class_name(self.dec, b)
            if c in PROJECT_CLASSES or (c or "").startswith("DBView"):
                self.project[eid] = b
        self.update(self.project)
        self._graphs = {}
        self._classes = {}
        self._of = {}  # {(classes, id(ids)): (ids, result)}: of() once per document and classes
        self.params = {}  # {element id: its own FamilyParams values} (_params)
        self.sizes = {}  # {family id: what its dimensions hold} (_dimensions)

    def cls(self, eid):
        c = self._classes.get(eid, False)
        if c is False:
            b = self.get(eid)
            c = self._classes[eid] = objgraph.class_name(self.dec, b) if b is not None else None
        return c

    def graph(self, eid):
        if eid not in self._graphs:
            try:
                self._graphs[eid] = self.dec.graph(self[eid])
            except Exception:  # absent, or a layout the catalog does not describe as stored
                self._graphs[eid] = None
        return self._graphs[eid]

    def fields(self, eid):
        g = self.graph(eid)
        return g.objects[0].fields if g is not None else {}

    def of(self, classes, ids=None):
        """The ids (of `ids`, or every record) whose class is one of `classes`, ascending.

        Kept per `ids` object: each placed instance asks of its family document's members again
        (5.9 million class lookups for an MEP model's first print)."""
        key = (classes, id(ids))
        held = self._of.get(key)
        if held is not None and held[0] is ids:
            return held[1]
        out = tuple(i for i in sorted(self if ids is None else ids) if self.cls(i) in classes)
        self._of[key] = (ids, out)
        return out


def records(path):
    return _records(str(path))


@functools.lru_cache(maxsize=1)  # one file's at a time: a large link's records run to a few hundred MB
def _records(path):
    _held[0] = path
    return Records(path)


_held = [None]  # the path whose records _records holds


def forget_records(path):
    """Drop the records held, if they are `path`'s (memory.forget)."""
    if _held[0] == str(path):
        _records.cache_clear()
        _held[0] = None


def element_id(v):
    """An ElementId field's id, negative (built-in) ids included; None when absent."""
    x = v.get("m_id", {}).get("m_id64") if isinstance(v, dict) else None
    return x


def _doc_key(g):
    """The content key of the document a Family's FamilyDocument names, or None."""
    fd = next((o for o in g.objects if o.name == "FamilyDocument"), None)
    return fd.fields["m_contentDocGUID"]["m_guid"] if fd is not None else None


@dataclass
class _Head:
    """What _documents reads of a Family: its m_famId, the document its FamilyDocument names, its
    name, category and, for a document's own Family, its member ids (its ElementIdIndexPairSet)."""
    fam: int | None
    doc: object
    name: str
    category: int | None
    members: set


def _heads(recs):
    """{Family id: _Head} of every Family in the file, each decoded once and its graph not kept:
    a Family's graph runs to a quarter of a megabyte (its members, symbols and parameters), and
    holding them, twice decoded, was 1.2 GB of a large MEP model's 4,574 families, a third of its
    print's peak while its family documents were built."""
    out = {}
    for eid in recs.of(("Family",)):
        try:
            g = recs.dec.graph(recs[eid])
        except Exception:  # as Records.graph: a layout the catalog does not describe as stored
            continue
        f = g.objects[0].fields
        fam, doc = objgraph.ref(f.get("m_famId")), _doc_key(g)
        members = {objgraph.ref(e["m_elementId"]) for o in g.objects if o.name == "ElementIdIndexPairSet"
                   for e in o.fields.get("m_data", [])} - {None} if fam is None and doc is None else set()
        out[eid] = _Head(fam, doc, f.get("m_name") or "", element_id(f.get("m_categoryId")), members)
    return out


def _own_family(heads, recs, bodies):
    """A document's own Family: no m_famId and no FamilyDocument."""
    for eid in recs.of(("Family",), bodies):
        h = heads.get(eid)
        if h is not None and h.fam is None and h.doc is None:
            return eid
    return None


@memory.per_file
def documents(path, standalone=False):
    """{Family id: FamilyDoc} of every Family whose FamilyDocument names a loaded document (the
    project's families and the families documents nest); with `standalone`, also each document's
    own Family id (an annotation family placed by itself, such as a text stamp)."""
    out, own = _documents(str(path))
    return {**out, **own} if standalone else out


@memory.per_file
def _documents(path):
    """documents' ({Family id: FamilyDoc}, {each document's own Family id: FamilyDoc}), each
    document's curves built once for both (Snowdon Architectural: 500 documents, 8 s twice)."""
    recs = records(path)
    heads = _heads(recs)
    docs = {}
    for key, bodies in recs.docs.items():
        own = _own_family(heads, recs, bodies)
        if own is None:
            continue
        docs[key] = FamilyDoc(own, "", heads[own].members & recs.keys(), heads[own].category)
    from ..model import pens
    from . import patterns
    from .fills import INVISIBLE
    solid = patterns.solid_ids(path)
    invisible = {sid for sid, (cat, _kind) in pens.style_categories(path).items() if cat == INVISIBLE}
    for d in docs.values():
        _build(recs, d, invisible, solid)
    recs._graphs.clear()  # decoded on demand again: kept, every file's graphs outgrow the memory a print has
    out, first = {}, {}
    for eid, h in heads.items():
        key, name = h.doc, h.name
        if key not in docs:
            continue
        out[eid] = dataclasses.replace(docs[key], name=name)
        if key not in first or (eid in recs.project and first[key][0] not in recs.project):
            first[key] = (eid, name)  # the document's name: its first project family's, else its first nesting family's
    return out, {d.family_id: dataclasses.replace(d, name=first.get(k, (0, ""))[1]) for k, d in docs.items()}


def _build(recs, d, invisible=frozenset(), solid=frozenset()):
    """A document's curves, less those in <Invisible lines> (`invisible`, their line styles),
    which Revit does not print: a masking region's boundary."""
    import numpy as np
    cvs = [cv for i in recs.of(("CurveElem",), d.members) if (cv := curve(i, recs.graph(i))) and cv.style not in invisible]
    if len(cvs) >= 4:
        all_pts = np.vstack([np.array(c.points) for c in cvs])
        p_min = np.percentile(all_pts[:, :2], 2, axis=0)
        p_max = np.percentile(all_pts[:, :2], 98, axis=0)
        kept = []
        for c in cvs:
            pts = np.array(c.points)
            if len(pts) == 2:
                c_min, c_max = pts[:, :2].min(0), pts[:, :2].max(0)
                if max(p_min[0] - c_min[0], c_max[0] - p_max[0], p_min[1] - c_min[1], c_max[1] - p_max[1]) > 1.5:
                    continue
            kept.append(c)
        cvs = kept
    d.curves = cvs
    d.fills = _fills(recs, d, solid)


def _fills(recs, d, solid=frozenset()):
    """A document's masking regions (FilledRegion m_bMasking) and solid filled regions as
    [(region id, [ring], colour)]: the rings their boundaries close (the CurveElems whose
    SketchMembership.m_groupId is the region's m_sketchId), in family feet, an inner ring a hole.
    Revit fills them under the family's own lines, hiding what was drawn before it: a mask white
    (a breaker symbol's cuts the cable it sits on at its contacts, in an MEP model's
    schematics), a solid region in its type's colour (_region_colour), white too (that model's
    panel symbols: 770 regions of a type "White"; a distribution board's half filled black).
    `solid`: the project's solid patterns (patterns.solid_ids), which a family's types name too. A
    region of a type with a pattern of lines (one patterns.by_id reads) is not drawn yet."""
    from shapely.ops import polygonize
    regions = {}
    for i in recs.of(("FilledRegion",), d.members):
        f = recs.fields(i)
        if f.get("m_bMasking"):
            regions[objgraph.ref(f.get("m_sketchId"))] = (i, (1.0, 1.0, 1.0))
            continue
        attr = recs.fields(objgraph.ref(f.get("m_attrId")))
        if objgraph.ref(attr.get("m_fillPatternElemId")) in solid:
            regions[objgraph.ref(f.get("m_sketchId"))] = (i, _region_colour(recs, attr))
    if not regions:
        return []
    edges = {}
    for i in recs.of(("CurveElem",), d.members):
        g = recs.graph(i)
        member = next((o for o in g.objects if o.name == "SketchMembership"), None) if g is not None else None
        sketch = objgraph.ref(member.fields.get("m_groupId")) if member is not None else None
        if sketch in regions and (cv := curve(i, g)):
            edges.setdefault(sketch, []).append([tuple(round(c, 9) for c in p[:2]) for p in cv.points])
    out = []
    for sketch, lines in edges.items():
        rings = _region_rings(polygonize(lines))
        if rings:
            rid, colour = regions[sketch]
            out.append((rid, [[(x, y, 0.0) for x, y in r] for r in rings], colour))
    order = _draw_order(recs, d)
    return sorted(out, key=lambda f: order.get(f[0], len(order)))


def _draw_order(recs, d):
    """{element id: place} of the elements a family's own plan view lists in its draw order, back
    to front, those it does not list in front of them (as a project view's, views.draw_order): a
    flow arrow's mask, sent behind its two black heads, had hidden them."""
    for i in recs.of(("DBViewPlan",), d.members):
        g = recs.graph(i)
        mgr = next((o for o in g.objects if o.name == "DrawOrderMgr"), None) if g is not None else None
        if mgr is not None and mgr.fields.get("m_aDrawOrder"):
            return {objgraph.ref(x): k for k, x in enumerate(mgr.fields["m_aDrawOrder"])}
    return {}


def _region_rings(faces):
    """The rings of a sketch's faces (polygonize's), each once: a loop inside another is a face of
    its own and the outer face's hole, so its ring is listed once and filling even-odd keeps it a
    hole."""
    out, seen = [], set()
    for face in faces:
        for ring in (face.exterior, *face.interiors):
            key = frozenset(tuple(round(c, 6) for c in p) for p in ring.coords)
            if key not in seen:
                seen.add(key)
                out.append(list(ring.coords))
    return out


def _region_colour(recs, attr):
    """A filled region type's colour (its m_lineAndTextAttr category's first graphics style's
    m_color), black where not read; white stays white, unlike a text's (titleblock.type_colour)."""
    cat = objgraph.ref((attr.get("m_lineAndTextAttr") or {}).get("m_categoryId"))
    styles = recs.fields(cat).get("m_gstyleIds") or [] if cat is not None else []
    colour = _style_colour(recs, objgraph.ref(styles[0])) if styles else None
    return colour or (0.0, 0.0, 0.0)


BOUND = 0x1000000  # GInfo.m_flags: a bounded curve; an arc without it is a full turn (its m_endParams equal, or 2 pi apart)


def curve(eid, g):
    """A CurveElem's line, arc or ellipse (CurveElemDriver.m_pCrv; GEllipse: m_xLen, m_yLen for
    the radius), arcs sampled every pi/32 (at least 8 segments), or None."""
    if g is None:
        return None
    drv = next((i for i, o in enumerate(g.objects) if o.name == "CurveElemDriver"), None)
    j = g.target(drv, g.objects[drv].fields.get("m_pCrv")) if drv is not None else None
    if j is None:
        return None
    o = g.objects[j]
    f = o.fields
    style = objgraph.ref((f.get("m_GInfo") or {}).get("m_categoryId"))
    if o.name == "GLine":
        t0, t1 = f["m_endParams"]
        p, d = f["m_origin"], f["m_dirVec"]
        return Curve(eid, [tuple(p[k] + t0 * d[k] for k in range(3)), tuple(p[k] + t1 * d[k] for k in range(3))], style)
    if o.name in ("GArc", "GEllipse"):
        a0, a1 = f["m_endParams"]
        if not f["m_GInfo"]["m_flags"] & BOUND:
            a1 = a0 + 2 * math.pi  # unbound: a full circle or ellipse
        if not a1 > a0:
            return None
        cen, xa, ya = f["m_center"], f["m_xVec"], f["m_yVec"]
        rx, ry = (f["m_radius"], f["m_radius"]) if o.name == "GArc" else (f["m_xLen"], f["m_yLen"])
        n = max(8, int((a1 - a0) / (math.pi / 32)))
        pts = []
        for i in range(n + 1):
            a = a0 + (a1 - a0) * i / n
            ca, sa = rx * math.cos(a), ry * math.sin(a)
            pts.append(tuple(cen[k] + ca * xa[k] + sa * ya[k] for k in range(3)))
        return Curve(eid, pts, style)
    return None


def instance_family(recs, iid):
    """The Family a FamilyInstance places: InstanceInfo.m_symbolId (or m_masterSymbolId), the
    FamilySymbol's m_familyId."""
    g = recs.graph(iid)
    if g is None:
        return None
    info = next((o for o in g.objects if o.name == "InstanceInfo"), None)
    sym = objgraph.ref(info.fields.get("m_symbolId")) if info is not None else None
    if recs.cls(sym) != "FamilySymbol":
        sym = objgraph.ref(g.objects[0].fields.get("m_masterSymbolId"))
    return objgraph.ref(recs.fields(sym).get("m_familyId")) if sym is not None else None


def composed(path, family_id, depth=0, standalone=False):
    """A family's curves with its nested families': each FamilyInstance in its document draws
    its symbol's family through the instance's transform (a door: its own lines and its "Door
    Swing-Single" arc). A nested 2D family (every curve at z = 0 in its own coordinates) placed
    with its plane not horizontal is left out: view-specific families show only in views
    parallel to their plane (Snowdon's windows: the "Filled Arrow" opening marks, stood on the
    wall plane for the elevations)."""
    import numpy as np
    docs = documents(path, standalone)
    d = docs.get(family_id)
    if d is None or depth > 4:
        return []
    out = [c.points for c in d.curves]
    recs = records(path)
    tr = instance_transforms(path)
    for i in recs.of(("FamilyInstance",), d.members):
        fam = instance_family(recs, i)
        if i not in tr or fam not in docs or fam == family_id:
            continue
        m = tr[i]
        nested = composed(path, fam, depth + 1, standalone)
        if nested and abs(m[2, 2]) < 1 - 1e-6 and all(abs(z) < 1e-6 for pts in nested for _x, _y, z in pts):
            continue  # a 2D family (all its curves in its own XY plane) stood on a plane that is not a plan: it does not show in plans
        for pts in nested:
            w = np.c_[np.array(pts), np.ones(len(pts))] @ m.T
            out.append([tuple(p[:3]) for p in w])
    return out


class Symbols:
    """A geometry source's family graphics: its saved graphics and its placement."""

    def __init__(self):
        self.saved = None  # savedgraphics.Saved: the link's saved graphics, drawn in preference
        self.place = None  # the link's 4x4 placement in the model
        self.link = None  # the link's type (RvtLinkSymbol) id; None for the model itself


def _instance_transforms(path):
    """{FamilyInstance id: 4x4 transform from the family's coordinates} of the file's model
    instances, the project's and those nested in its loaded families' documents
    (objgraph.embedded_bodies): InstanceInfo.m_Trf (m_3x3 rows, m_or origin). An instance a view
    owns (view_owned: detail items; annotation symbols, whose m_Trf carries the view's scale) is
    included: a nested one in a family's view is drawn with its family (a door's swing symbol).

    The 3x3's rows are the rotation's rows, not the family axes: read as columns, every instance
    turned by +-90 or +-120 degrees came out turned the other way against the blocks Revit's DXF
    export places for the same elements (Snowdon: chairs, beams, double-hung windows).

    Handedness comes from the symbol, not the instance's flip flags: InstanceInfo.m_symbolId
    names a flip variant of the type (FamilySymbol with m_masterId the type; Revit's DXF names its
    blocks by these ids), and a variant with m_mirrored is the family mirrored in its y axis.
    Checked on Snowdon's linked models against Revit's DXF: of the instances whose symbol is
    mirrored, about 116 in 127 fit only so. FamilyInstance's m_flippedX / m_flippedY are already
    folded into which variant the instance uses and are not applied again."""
    import numpy as np
    from ..core import objgraph
    # the symbols and instances sorted out of every record once: each elements() over all of them
    # read every record's class again (2.1 million in the browser version's first print of Snowdon
    # HVAC and its six links, 24 s of it)
    dec = objgraph.decoder(path)
    symbols, instances = {}, {}
    for bodies in (objgraph.channel_bodies(path, 102), *objgraph.embedded_bodies(path, 102).values()):
        for eid, body in bodies.items():
            c = objgraph.class_name(dec, body)
            if c == "FamilyInstance":
                instances[eid] = body
            elif c == "FamilySymbol":
                symbols[eid] = body
    # the root's field alone: the symbols' whole graphs are decoded for nothing else here
    mirrored = {eid: bool(f.get("m_mirrored")) for eid, f in objgraph.root_fields(path, ("m_mirrored",), symbols).items()}
    out = {}
    for eid, g in objgraph.elements(path, ("FamilyInstance",), instances):
        info = next((o for o in g.objects if o.name == "InstanceInfo" and "m_Trf" in o.fields), None)
        if info is None:
            continue
        t = info.fields["m_Trf"]
        m = np.eye(4)
        m[:3, :3], m[:3, 3] = t["m_3x3"], t["m_or"]
        if mirrored.get(objgraph.ref(info.fields.get("m_symbolId"))):
            m = m @ np.diag([1.0, -1.0, 1.0, 1.0])
        out[eid] = m
    return out


def _view_owned(path):
    """{FamilyInstance id: owner view id} of the project's instances a view owns
    (m_ownerDBViewId): they show only in that view, never through a link."""
    from ..core import objgraph
    # the roots alone, not each instance's whole graph (Snowdon Architectural: 7,787 instances,
    # whose graphs _instance_transforms and instance_family decode again)
    bodies = objgraph.channel_bodies(path, 102)
    ids = objgraph._class_index(path).get("FamilyInstance", ())
    out = {}
    for eid, f in sorted(objgraph.root_fields(path, ("m_ownerDBViewId",), {i: bodies[i] for i in ids}).items()):
        v = objgraph.ref(f.get("m_ownerDBViewId"))
        if v is not None:
            out[eid] = v
    return out


def _categories_by_name(path):
    """{family name: BuiltInCategory}: Family.m_name and m_categoryId (RPC Shrub: Planting
    -2001360), the first family of a name in id order."""
    from ..core import objgraph
    out = {}
    for _eid, g in objgraph.elements(path, ("Family",)):
        f = g.objects[0].fields
        cat = (f.get("m_categoryId") or {}).get("m_id", {}).get("m_id64")
        if f.get("m_name") and cat is not None and cat < -1:
            out.setdefault(f["m_name"], cat)
    return out


MODULES = ("families", "savedgraphics", "pens", "container", "schema", "titleblock", "objgraph", "registry", "patterns")


def _disk(name, fn):
    @functools.cache
    def wrapper(path):
        from ..core import diskcache
        return diskcache.cached(path, name, MODULES, lambda: fn(path))
    wrapper.__doc__ = fn.__doc__
    return wrapper


instance_transforms = _disk("instance_transforms", _instance_transforms)
categories_by_name = _disk("categories_by_name", _categories_by_name)
view_owned = _disk("view_owned", _view_owned)
sheet_annotations = _disk("sheet_annotations", lambda path: _sheet_annotations(path))
elevation_marks = _disk("elevation_marks", lambda path: _elevation_marks(path))
device_symbols = _disk("device_symbols", lambda path: _device_symbols(path))




def family_texts(path, family_id, standalone=True):
    """The TextNote / TagNote elements of a family document: m_orig, m_upVec, m_baseVec, the
    RTF (RtfData), m_flags, and the note type's (m_attrId) m_textBoxVisibility and Color. Read
    once per family (an MEP model's 5,312 annotation instances asked 1.4 s of it again)."""
    return list(_family_texts(str(path), family_id, standalone))


@memory.per_file
def _family_texts(path, family_id, standalone):
    from . import titleblock
    d = documents(path, standalone=standalone).get(family_id)
    if d is None:
        return []
    recs = records(path)
    readable = bool(recs.fields(family_id).get("m_keepTextReadable"))
    out = []
    for i in recs.of(("TagNote", "TextNote"), d.members):
        g = recs.graph(i)
        if g is None:
            continue
        f = g.objects[0].fields
        rtf = next((bytes(o.fields["m_arrRtfStream"]) for o in g.objects if o.name == "RtfData"), b"")
        if b"{\\rtf" in rtf:
            rtf = rtf[rtf.index(b"{\\rtf"):].decode("cp1252", "replace")
            (lines, size), family = titleblock.rtf_lines(rtf), titleblock.rtf_family(rtf)
        elif f.get("m_arrTextFragments"):  # before Revit 2017
            lines = titleblock.fragment_lines(f["m_arrTextFragments"])
            family, size = _type_font(recs, objgraph.ref(f.get("m_attrId")))
        else:
            continue
        boxed = bool(recs.fields(objgraph.ref(f.get("m_attrId"))).get("m_textBoxVisibility"))
        align = titleblock.alignment(f["m_flags"])
        parts = [titleblock.LabelPart(d["m_paramId"]["m_id"]["m_id64"], d.get("m_prefix") or "", d.get("m_suffix") or "",
                                      bool(d.get("m_bLeadingLineBreak")), int(d.get("m_leadingSpaces") or 0))
                 for d in f.get("m_paramDataFormattingArr", []) if isinstance(d, dict) and "m_paramId" in d]
        param = parts[0].param if parts else None
        out.append(FamilyText(tuple(f["m_orig"]), tuple(f["m_upVec"]), tuple(f["m_baseVec"]), lines, size,
                              family, f["m_flags"] & 0xFFFF, align, boxed, param, i,
                              _type_colour(path, recs, objgraph.ref(f.get("m_attrId"))), _width_factor(recs, objgraph.ref(f.get("m_attrId"))),
                              _wrap_width(f), parts if len(parts) > 1 else [], readable))
    return out


def _type_font(recs, type_id):
    """(font name, printed size in points) of a family document's text or label type, by its FontElem."""
    from . import titleblock
    attr = recs.fields(type_id).get("m_lineAndTextAttr") or {} if type_id is not None else {}
    g = recs.graph(objgraph.ref(attr.get("m_fontId"))) if attr.get("m_fontId") else None
    font = next((o.fields for o in g.objects if o.name == "Font"), {}) if g is not None else {}
    name = font.get("m_name") or "Arial"
    return name, titleblock.printed_size(font["m_size"], family=name) if font.get("m_size") else 9.5


def _wrap_width(f):
    """The width a family's text or label (its fields `f`) wraps at, feet; None where its lines stay
    whole: m_bNoWrapping, or m_useNonBreakSpaces, a label's "Wrap between parameters only", whose
    values keep their spaces together (an MEP model's room tags run past their boxes; its schematic
    rooms' labels, without it, wrap)."""
    return None if f.get("m_bNoWrapping") or f.get("m_useNonBreakSpaces") else f.get("m_lineWidth") or None


def _width_factor(recs, type_id):
    """A text or label type's Width Factor, 1 where it sets none (titleblock.width_factors reads
    the project's own types; a family document's are among its records)."""
    from . import titleblock
    g = recs.graph(type_id) if type_id is not None else None
    for o in g.objects if g is not None else ():
        for e in (o.fields.get("m_paramSet") or []) if o.name == "ParamValueSetDouble" else ():
            w = e.get("m_value")
            if e["m_paramId"]["m_id"]["m_id64"] == titleblock.TEXT_WIDTH_SCALE and isinstance(w, float) and 0.01 <= w <= 100:
                return w
    return 1.0


def _type_colour(path, recs, type_id):
    """A text or label type's colour (titleblock.type_colour), None for black: a project's type
    (an instance's variant's labels take one: an MEP model's level heads) by the project's
    categories and styles, which the records leave out; a family document's by its own."""
    from . import titleblock
    if type_id in recs.project:
        return titleblock.type_colours(path).get(type_id)
    return titleblock.type_colour(recs.fields, lambda s: _style_colour(recs, s), type_id)


def _style_colour(recs, style_id):
    """A graphics style's (GStyleElem's GStyle) m_color, 0xBBGGRR, as (r, g, b) 0..1; None where unread."""
    g = recs.graph(style_id) if style_id is not None else None
    style = next((o.fields for o in g.objects if o.name == "GStyle"), None) if g is not None else None
    c = style.get("m_color") if style else None
    if not isinstance(c, int) or not 0 <= c <= 0xFFFFFF:
        return None
    return ((c & 0xFF) / 255, ((c >> 8) & 0xFF) / 255, ((c >> 16) & 0xFF) / 255)


IS_VISIBLE = -1006205  # an element's "Visible" in its family document (ParamValueSetInt)


def _caption(recs, param_id):
    """A parameter element's name (its ParamDef*'s m_caption), or None."""
    g = recs.graph(param_id) if param_id is not None else None
    for o in g.objects if g is not None else ():
        if o.name.startswith("ParamDef") and "m_caption" in o.fields:
            return o.fields["m_caption"]
    return None


def visibility(recs, d):
    """{element id: (parameter name or None, visible by default)} of a family document's
    elements: their Visible (IS_VISIBLE) as stored, and the family parameter that drives it, where
    one does (FamilyParametrizedElemParamsCell m_paramDrivenData: m_elemPropId IS_VISIBLE,
    m_famParamId a Yes/No parameter of the document, named as the project names its own copy)."""
    out = {}
    for i in recs.of(("CurveElem", "TextNote", "TagNote", "FamilyInstance", "FilledRegion"), d.members):
        g = recs.graph(i)
        if g is None:
            continue
        shown, driver = True, None
        for o in g.objects:
            if o.name == "ParamValueSetInt":
                for e in o.fields.get("m_paramSet", []):
                    if element_id(e.get("m_paramId")) == IS_VISIBLE:
                        shown = bool(e.get("m_value", 1))
            elif o.name == "FamilyParametrizedElemParamsCell":
                for e in o.fields.get("m_paramDrivenData", []):
                    if element_id(e.get("m_elemPropId")) == IS_VISIBLE:
                        driver = _caption(recs, objgraph.ref(e.get("m_famParamId")))
        if driver is not None or not shown:
            out[i] = (driver, shown)
    # a region's boundary (a curve in a sketch, SketchMembership m_groupId, whose VarSketch has a
    # user, m_userId: a filled region) shows as its region does, itself shown by a parameter; any
    # other curve without visibility settings of its own (m_famElemVisibility -1: a reference
    # line, a stray sketch's line) is not drawn
    for i in recs.of(("CurveElem",), d.members):
        g = recs.graph(i)
        if g is None:
            continue
        member = next((o for o in g.objects if o.name == "SketchMembership"), None)
        sketch = recs.graph(objgraph.ref(member.fields.get("m_groupId"))) if member is not None else None
        user = objgraph.ref(sketch.objects[0].fields.get("m_userId")) if sketch is not None else None
        if user is not None:
            out[i] = out.get(user, (None, True))
        elif g.objects[0].fields.get("m_famElemVisibility", {}).get("m_flags") == -1:
            out[i] = (None, False)
    return out


class TypeRef(int):
    """A family type parameter's value: the FamilySymbol it names, in the family document that
    holds the parameter."""


def instance_values(recs, iid, symbol=None):
    """{parameter name: value} of a family instance's family parameters: its type's (the master
    symbol's, then its flip variant's; `symbol` instead, where its host chose its type), then its
    own, each a FamilyParams entry (m_paramId a ParamElemFamily of the project; Yes/No and
    integers in m_int, text in m_str, else m_value). A family type parameter's m_elemId is a
    NestedFamSymRefElem (m_famName, m_symName), whose m_foreignElemRef is the type it names in
    the document of its family, m_famId: a TypeRef."""
    g = recs.graph(iid)
    if g is None:
        return {}
    info = next((o for o in g.objects if o.name == "InstanceInfo"), None)
    chain = [symbol] if symbol is not None else [
        objgraph.ref(g.objects[0].fields.get("m_masterSymbolId")),
        objgraph.ref(info.fields.get("m_symbolId")) if info is not None else None]
    out = {}
    for i in [i for i in chain if i is not None] + [iid]:
        out.update(_params(recs, i))
    return out


def _params(recs, eid):
    """{parameter name: value} an element's own FamilyParams set (instance_values), read once per
    element: an MEP model's annotations read their types' 11,955 times (1.3 s)."""
    held = recs.params.get(eid)
    if held is not None:
        return held
    out = {}
    g = recs.graph(eid)
    for o in g.objects if g is not None else ():
        if o.name != "FamilyParams":
            continue
        for e in o.fields.get("m_params", []):
            name = _caption(recs, objgraph.ref(e.get("m_paramId")))
            if name is None:
                continue
            ref = objgraph.ref(e.get("m_elemId"))
            if ref is not None and recs.cls(ref) == "NestedFamSymRefElem":
                named = (recs.fields(ref).get("m_foreignElemRef") or {}).get("m_id64")
                if named:
                    out[name] = TypeRef(named)
                continue
            if ref is not None and recs.cls(ref) == "FamilySymbol":  # named itself (an elevation mark's "Arrow Type")
                out[name] = TypeRef(ref)
                continue
            out[name] = e.get("m_str") or (e.get("m_int") if e.get("m_value") in (0, 0.0, None) else e.get("m_value"))
    recs.params[eid] = out
    return out


def nested_values(recs, iid, host_values):
    """(the Family a nested instance draws, its values): the type its host's family type
    parameter chooses (FamilyParametrizedElemParamsCell m_paramDrivenData, m_bIsSymbol: the
    host parameter m_famParamId sets the instance's type), else its own; its values from that
    type, its own, and those its host's parameters drive (associated)."""
    symbol = None
    g = recs.graph(iid)
    for o in g.objects if g is not None else ():
        if o.name == "FamilyParametrizedElemParamsCell":
            for e in o.fields.get("m_paramDrivenData", []):
                if e.get("m_bIsSymbol"):
                    chosen = host_values.get(_caption(recs, objgraph.ref(e.get("m_famParamId"))))
                    if isinstance(chosen, TypeRef) and recs.cls(chosen) == "FamilySymbol":
                        symbol = int(chosen)
    fam = objgraph.ref(recs.fields(symbol).get("m_familyId")) if symbol is not None else None
    return (fam if fam is not None else instance_family(recs, iid),
            {**instance_values(recs, iid, symbol), **associated(recs, iid, host_values, symbol)})


def _shown(vis, values, eid):
    driver, default = vis.get(eid, (None, True))
    if driver is not None and driver in values:
        return bool(values[driver])
    return default


@functools.lru_cache(maxsize=1)
def _saved(path):
    """(savedgraphics.Link, {GStyleElem id: category}) of a file."""
    from . import savedgraphics
    return savedgraphics.Link(path), savedgraphics._style_categories(path)


@memory.per_file
def _own_curves(path, sym):
    """savedgraphics.own_curves of a type variant, once: an MEP model's 5,161 annotation
    instances name 1,238 variants, and its sheets' annotations took 17.9 s to work out with
    each instance's walked, 12.1 s with each variant's walked once."""
    from . import savedgraphics
    link, styles = _saved(path)
    return savedgraphics.own_curves(link, sym, styles)


def _variant(recs, iid):
    """The type an instance is drawn as, made for its values: InstanceInfo.m_symbolId, or None."""
    g = recs.graph(iid)
    info = next((o for o in g.objects if o.name == "InstanceInfo"), None) if g is not None else None
    return objgraph.ref(info.fields.get("m_symbolId")) if info is not None else None


def _saved_own(path, recs, iid):
    """An instance's own curves as Revit regenerated them for its values (savedgraphics.own_curves
    of its type variant, InstanceInfo.m_symbolId), as Styled lists; None where the file holds no
    graphics for that type (the family document's curves stand)."""
    sym = _variant(recs, iid)
    if sym is None:
        return None
    # a mirrored variant's graphics are stored mirrored, and instance_transforms mirrors the
    # family's coordinates for it: mirrored here first, they are drawn as stored
    flip = -1.0 if recs.fields(sym).get("m_mirrored") else 1.0
    own = _own_points(str(path), sym, flip)
    if own is None:
        return None
    out = []
    for pts, style in own:  # each instance its own lists, of the variant's points
        c = Styled(pts)
        c.style = style
        out.append(c)
    return out


@memory.per_file
def _own_points(path, sym, flip):
    """A type variant's own curves (_own_curves) as (points as float tuples, y times `flip`; line
    style or None), once per variant: made for each of an MEP model's 5,161 annotation
    instances, they were 0.67 s of its sheets' annotations for its 1,238 variants."""
    own = _own_curves(path, sym)
    if own is None:
        return None
    return [([(float(x), flip * float(y), float(z)) for x, y, z in pts], style if style is not None and style >= 0 else None)
            for pts, style in own]


def _visibility_of(recs, docs, known, fam):
    """A family's visibility(), kept in `known`."""
    if fam not in known:
        known[fam] = visibility(recs, docs[fam])
    return known[fam]


def _sheet_annotations(path):
    """Annotation family instances (generic annotations, tags, symbols) in the file's views:
    [(owner view id, 4x4 transform, [curve point lists], [FamilyText], BuiltInCategory, instance id
    (None for one a title block nests))], each drawing its symbol's family document (instance_family)."""
    path = str(path)
    docs = documents(path, standalone=True)
    recs = records(path)
    views = ("DBViewDrafting", "DBViewAnonDrafting", "DBViewLegend", "DBViewPlan", "DBViewSheet", "DBView3d",
             "DBViewSection")
    out = []
    vis_of: dict = {}
    seen = functools.partial(_visibility_of, recs, docs, vis_of)
    for iid, m in instance_transforms(path).items():
        owner = objgraph.ref(recs.fields(iid).get("m_ownerDBViewId"))
        fam = instance_family(recs, iid)
        if recs.cls(owner) not in views or fam not in docs:
            continue
        vis, values = seen(fam), instance_values(recs, iid)
        # the type variant's text notes (what the instance's values make of the family's, shown
        # or not, filled in), and the family document's others (labels, and notes it shows)
        variant = _variant_texts(path, recs, iid)
        said = {ln[0] for t in variant for ln in t.lines}
        held = _variant_labels(path, _variant(recs, iid))
        texts = variant + [_labelled(recs, t, values) for t in family_texts(path, fam)
                           if _shown(vis, values, t.element_id) and not ({ln[0] for ln in t.lines} & said) and _printed_label(t, held)]
        category = element_id(recs.fields(fam).get("m_categoryId"))
        if category != TITLE_BLOCKS:  # whose nested families are drawn apart (_nested)
            # a type variant with texts holds its nested labels' too, filled in (1,246 of an MEP
            # model's 1,467; each at the label's own place or saying the same)
            texts += [t for t in _nested_texts(path, docs, recs, fam, evaluated(recs, docs[fam], values), seen) if t.param is None or not variant]
        own = _saved_own(path, recs, iid) if category != TITLE_BLOCKS else None
        curves = _visible_curves(path, docs, recs, fam, vis, values, vis_of, own=own, along=own is not None and _line_based(recs, iid))
        if texts or curves:
            out.append((owner, m, curves if category == TITLE_BLOCKS else _stacked(path, recs, iid, curves), texts, category, iid))
        if category == TITLE_BLOCKS:
            nested = _nested(path, docs, recs, owner, m, fam, vis, evaluated(recs, docs[fam], values), vis_of)
            saved = _saved_title_block(path, recs, iid)
            if saved is not None:
                lines, fills = saved
                nested = [(o, mm, [c for c in cs if getattr(c, "fill", None) is not None], ts, cat, i) for o, mm, cs, ts, cat, i in nested]
                known = [_fill_box(c, mm) for _o, mm, cs, *_ in [(owner, m, curves), *nested] for c in cs if getattr(c, "fill", None) is not None]
                fills = [c for c in fills if not any(max(map(abs, map(float.__sub__, _fill_box(c, m), k))) < SAME_FILL_FT for k in known)]
                if fills:
                    out.append((owner, m, fills, [], category, iid))
                nested.append((owner, m, lines, [], GENERIC_ANNOTATIONS, None))
            out += nested
    return out


TITLE_BLOCKS = -2000280
GENERIC_ANNOTATIONS = -2000150


def _stacked(path, recs, iid, curves):
    """An instance's curves with its fills in the order its type variant's graphics have them,
    back to front: a speaker's white mask lies over its grey disc, drawn after it in the family.
    As they are where the variant does not hold each of them once."""
    fills = [c for c in curves if getattr(c, "fill", None) is not None]
    sym = _variant(recs, iid) if len(fills) > 1 else None
    if sym is None:
        return curves
    flip = -1.0 if recs.fields(sym).get("m_mirrored") else 1.0  # stored mirrored (_saved_own)
    boxes = _own_boxes(path, sym, flip)
    level = ((1.0, 0.0, 0.0, 0.0), (0.0, 1.0, 0.0, 0.0))
    places = []
    for c in fills:
        box = _fill_box(c, level)
        at = [k for k, b in enumerate(boxes) if max(map(abs, map(float.__sub__, box, b))) < SAME_FILL_FT / 4]
        if len(at) != 1:
            return curves
        places.append(at[0])
    if len(set(places)) != len(places):
        return curves
    order = iter([c for _k, c in sorted(zip(places, fills, strict=True), key=lambda p: p[0])])
    return [next(order) if getattr(c, "fill", None) is not None else c for c in curves]


@memory.per_file
def _own_boxes(path, sym, flip):
    """The boxes (_fill_box) of a type variant's solid fills (savedgraphics.own_fills), y times `flip`."""
    from . import savedgraphics
    out = []
    for rings in savedgraphics.own_fills(_saved(path)[0], sym):
        c = Styled(rings[0])
        c.rings = rings
        out.append(_fill_box(c, ((1.0, 0.0, 0.0, 0.0), (0.0, flip, 0.0, 0.0))))
    return out


SAME_FILL_FT = 0.002  # 0.6 mm: two fills whose boxes agree so are one


def _fill_box(c, m):
    """A fill's (x0, y0, x1, y1) through the transform `m`."""
    import numpy as np
    at = np.asarray([p for r in c.rings for p in r], dtype=float) @ np.asarray(m)[:2, :3].T + np.asarray(m)[:2, 3]
    return (*map(float, at.min(axis=0)), *map(float, at.max(axis=0)))


def _saved_title_block(path, recs, iid):
    """(curves, fills) as Styled lists that a title block's type holds in its saved graphics and
    titleblock.read_symbol does not read: what its nested families print (a key plan's walls, its
    arcs too, without the reference lines that place them) and its solid regions, an imported
    drawing's among them, of which the family document has none (a practice's name, missing from
    39 sheets). Revit keeps a type for each choice its formulas make. None where the file holds
    no graphics for the type: the family documents stand."""
    sym = _variant(recs, iid)
    own = _own_curves(str(path), sym) if sym is not None else None
    graph = recs.graph(sym) if own is not None else None
    if graph is None:
        return None
    ends = lambda a, b: frozenset(((round(a[0], 4), round(a[1], 4)), (round(b[0], 4), round(b[1], 4))))
    known = set()
    for o in graph.objects:
        if o.name == "GLine":
            (t0, t1), at, along = o.fields["m_endParams"], o.fields["m_origin"], o.fields["m_dirVec"]
            known.add(ends(*([p + t * d for p, d in zip(at, along)] for t in (t0, t1))))
    lines = []
    for pts, style in own:
        if style is None or style < 0 or len(pts) == 2 and ends(*pts) in known:
            continue  # without a style: an imported drawing's fill's edges, not stroked
        lines.append(Styled([tuple(map(float, p)) for p in pts]))
        lines[-1].style = style
    from . import savedgraphics
    fills = []
    for rings in savedgraphics.own_fills(_saved(str(path))[0], sym):
        fills.append(Styled(rings[0]))
        fills[-1].fill, fills[-1].rings = (0.0, 0.0, 0.0), rings
    return lines, fills


def _device_symbols(path):
    """The annotation symbols the model's families nest (a detector's circle round "PD", a floor
    box's square): ([(curves, [FamilyText])], {instance id: [(4x4 of the symbol in the model, its
    m_famElemVisibility m_flags, index of its curves and texts)]}). Revit draws one at the paper
    size its family has, whatever the view's scale, where the instance stands; an instance's saved
    graphics do not hold it. Only what an instance's own family nests: of 1,621 such devices in an
    MEP model none nests one deeper."""
    path = str(path)
    import numpy as np
    from ..model import pens
    docs, recs, tr, owned = documents(path, standalone=True), records(path), instance_transforms(path), view_owned(path)
    # lines By Category are in the project's Generic Annotations style (an emergency light's: 0.71 pt)
    default = next((s for s, (c, kind) in pens.style_categories(path).items() if c == GENERIC_ANNOTATIONS and kind == pens.PROJECTION), None)
    vis_of: dict = {}
    nests: dict = {}  # {family: [its nested annotation instances]}
    symbols, known, out, labels = [], {}, {}, {}
    seen = functools.partial(_visibility_of, recs, docs, vis_of)
    for iid, m in tr.items():
        if iid not in recs.project or iid in owned:
            continue
        fam = instance_family(recs, iid)
        if fam not in docs:
            continue
        if fam not in nests:
            nests[fam] = [i for i in recs.of(("FamilyInstance",), docs[fam].members) if i in tr and element_id(
                recs.fields(instance_family(recs, i)).get("m_categoryId")) == GENERIC_ANNOTATIONS]
        if not nests[fam]:
            continue
        values, lost = evaluated(recs, docs[fam], instance_values(recs, iid)), []
        for i in nests[fam]:
            sub, own = nested_values(recs, i, values)
            if not _shown(seen(fam), values, i):
                continue
            if sub not in docs:
                lost.append(i)
                continue
            own = evaluated(recs, docs[sub], own)
            key = sub, repr(sorted(own.items()))
            if key not in known:
                known[key] = len(symbols)
                curves = _visible_curves(path, docs, recs, sub, seen(sub), own, vis_of)
                for c in curves:
                    c.style = default if c.style is None else c.style
                symbols.append((curves, _visible_texts(path, docs, recs, sub, own, seen)))
            if any(symbols[known[key]]):
                out.setdefault(iid, []).append((m @ tr[i], recs.fields(i)["m_famElemVisibility"]["m_flags"], known[key]))
        if lost:  # nested families whose documents are not read: the words the instance's type has of them
            sid = _variant(recs, iid)
            if sid not in labels:
                labels[sid] = type_labels(recs, sid)
            for i in lost:
                for k, (text, at) in enumerate(labels[sid]):
                    if np.hypot(*(np.subtract(at, tr[i][:3, 3])[:2])) < SAME_LABEL_FT:
                        key = sid, k
                        if key not in known:
                            known[key] = len(symbols)
                            symbols.append(([], [text]))
                        place = np.eye(4)
                        place[:3, 3] = at
                        out.setdefault(iid, []).append((m @ place, recs.fields(i)["m_famElemVisibility"]["m_flags"], known[key]))
    return symbols, out


SAME_LABEL_FT = 0.1  # a type's label and the nested instance it is of: Snowdon's refrigerator's are 0 apart
HIMETRIC = 1 / 30480  # feet


def type_labels(recs, sid):
    """[(FamilyText, where it stands in the type's coordinates, feet)] of the annotations a family type
    (a FamilySymbol) nests, as Revit last made them: m_pretaggingGNodes, each a tree with a GRichText,
    and m_pretaggingTranslations, a place for each. The text is about that place in paper feet
    (m_modelOrigin, its box's upper left), the box m_layoutWidthHimetric by m_layoutHeightHimetric."""
    from . import titleblock
    g = recs.graph(sid) if recs.cls(sid) == "FamilySymbol" else None
    f = g.objects[0].fields if g is not None else {}
    out = []
    for node, at in zip(f.get("m_pretaggingGNodes") or (), f.get("m_pretaggingTranslations") or ()):
        stack, done = [g.target(0, node)], set()
        while stack:
            i = stack.pop()
            if i is None or i in done:
                continue
            done.add(i)
            t = g.objects[i].fields
            if g.objects[i].name == "GRichText" and t.get("m_arrRtfRawData"):
                rtf = bytes(t["m_arrRtfRawData"]).rstrip(b"\0").decode("cp1252", "replace")
                (lines, size), name = titleblock.rtf_lines(rtf), titleblock.rtf_family(rtf)
                x, y = (t[k]["m_xyz"] for k in ("m_modelXUnitVec", "m_modelYUnitVec"))
                a, b = t["m_layoutWidthHimetric"] * HIMETRIC / 2, -t["m_layoutHeightHimetric"] * HIMETRIC / 2
                middle = tuple(o + a * p + b * q for o, p, q in zip(t["m_modelOrigin"]["m_xyz"], x, y))
                out.append((FamilyText(middle, tuple(y), tuple(x), lines, size, name, 0x480, "centre",
                                       width_factor=t.get("m_widthScale") or 1.0, readable=bool(t.get("m_keepReadable"))), tuple(at)))
            stack += [g.target(i, p) for p in t.get("m_subNodes") or ()]
    return out


def _elevation_marks(path):
    """The elevation markers whose type has a family (InteriorElevAttributes m_elevationSymbolId):
    {InteriorElev id: ((the body's curves, its labels), {arrow id: (turned over, its view's right
    axis, its view's name, (its pointer's curves, its labels))})}, a label a (FamilyText,
    [(parameter, on a line of its own)]). The body nests a pointer for each of the marker's four
    arrows, in their order (m_arrowIds), some mirrored ("turned over": the third and fourth)."""
    import numpy as np
    path = str(path)
    docs, recs, tr = documents(path, standalone=True), records(path), instance_transforms(path)
    every = {name: {i: g.objects[0].fields for i, g in objgraph.elements(path, (name,))}
             for name in ("InteriorElev", "InteriorElevArrow", "InteriorElevAttributes", "DBViewType", "DBViewSection")}
    vis_of: dict = {}
    seen = functools.partial(_visibility_of, recs, docs, vis_of)

    def part(fam, values, nested=True):
        curves = _visible_curves(path, docs if nested else {fam: docs[fam]}, recs, fam, seen(fam), values, vis_of)
        return curves, [(t, _label_params(recs, t.element_id)) for t in family_texts(path, fam) if _shown(seen(fam), values, t.element_id)]
    out, bodies = {}, {}
    for eid, f in every["InteriorElev"].items():
        kind = every["DBViewType"].get(objgraph.ref(f.get("m_symbolId")), {})
        sym = objgraph.ref(every["InteriorElevAttributes"].get(objgraph.ref(kind.get("m_elevatnAttrId")), {}).get("m_elevationSymbolId"))
        fam = objgraph.ref(recs.fields(sym).get("m_familyId")) if recs.cls(sym) == "FamilySymbol" else None
        if fam not in docs:
            continue
        if sym not in bodies:
            values = evaluated(recs, docs[fam], _params(recs, sym))
            pointers = []
            for i in recs.of(("FamilyInstance",), docs[fam].members):
                sub, own = nested_values(recs, i, values)
                if i in tr and sub in docs and _shown(seen(fam), values, i):
                    pointers.append((bool(np.linalg.det(tr[i][:2, :2]) < 0), part(sub, evaluated(recs, docs[sub], own))))
            bodies[sym] = part(fam, values, nested=False), pointers
        body, pointers = bodies[sym]
        arrows = {}
        for a, pointer in zip(map(objgraph.ref, f.get("m_arrowIds", [])), pointers, strict=False):
            g = every["InteriorElevArrow"].get(a)
            if g is not None:
                view = every["DBViewSection"].get(objgraph.ref(g.get("m_dbViewId")), {})
                arrows[a] = (pointer[0], tuple(g["m_boundedSpace"]["m_basis"][0]), view.get("m_viewName") or "", pointer[1])
        out[eid] = body, arrows
    return out


def _label_params(recs, eid):
    """A label's parameters, [(parameter, on a line of its own)] (TagNote m_paramDataFormattingArr)."""
    return [(d["m_paramId"]["m_id"]["m_id64"], bool(d.get("m_bLeadingLineBreak"))) for d in recs.fields(eid).get("m_paramDataFormattingArr", [])
            if isinstance(d, dict) and "m_paramId" in d]


def _visible_texts(path, docs, recs, fam, values, seen, depth=0):
    """An annotation family's texts and those of the families it nests (_visible_curves' way), in
    its coordinates; `seen(fam)` a family's visibility()."""
    return ([_labelled(recs, t, values) for t in family_texts(path, fam) if _shown(seen(fam), values, t.element_id)]
            + _nested_texts(path, docs, recs, fam, values, seen, depth))


def _nested_texts(path, docs, recs, fam, values, seen, depth=0):
    """_visible_texts of the families an annotation family nests alone, in its coordinates (the
    "M" of a meter's symbol)."""
    out, tr = [], instance_transforms(path)
    for i in recs.of(("FamilyInstance",), docs[fam].members) if depth <= 4 else ():
        nested, own = nested_values(recs, i, values)
        if i not in tr or nested not in docs or nested == fam or not _shown(seen(fam), values, i):
            continue
        m = tr[i]
        turned = lambda p, w, m=m: tuple((m @ (*p, w))[:3].tolist())
        for t in _visible_texts(path, docs, recs, nested, evaluated(recs, docs[nested], own), seen, depth + 1):
            out.append(dataclasses.replace(t, origin=turned(t.origin, 1.0), up=turned(t.up, 0.0), base=turned(t.base, 0.0)))
    return out

# a family parameter's formula (the document's own Family, FamilyParams m_params[].m_oExpression):
# a tree of BinaryOperatorExpression (m_binaryOperator), FunctionExpression (m_function, its
# arguments), ParameterExpression (m_paramId), NumberConstantExpression (m_value) and
# StringConstantExpression. The codes read so far, from a key plan's tile switches
# ("if(and(Drawing Number = 13, or(Package Number = 7, Package Number = 8)), 1, 2) < 2"):
COMPARE = {6: lambda a, b: a == b, 7: lambda a, b: a > b, 8: lambda a, b: a < b}
FUNCTIONS = {10: "if", 11: "or", 12: "and"}


class _Unknown(Exception):
    """A formula with a part not read, or a value it needs not known: its stored value stands."""


def _formula(recs, g, i, depth=0):
    """A formula's tree as tuples: ("num", v), ("str", s), ("param", caption), ("cmp", code, a,
    b), ("fn", name, args); None where a part is not read."""
    if i is None or not 0 <= i < len(g.objects) or depth > 32:
        return None
    o = g.objects[i]
    f = o.fields
    kids = []
    for v in f.values():
        for ptr in v if isinstance(v, list) else [v]:
            if getattr(ptr, "token", 0) != 0:
                kids.append(_formula(recs, g, g.target(i, ptr), depth + 1))
    if o.name == "NumberConstantExpression":
        return ("num", f.get("m_value"))
    if o.name == "StringConstantExpression":
        return ("str", f.get("m_value") if isinstance(f.get("m_value"), str) else f.get("m_str", ""))
    if o.name == "ParameterExpression":
        cap = _caption(recs, objgraph.ref(f.get("m_paramId")))
        return ("param", cap) if cap else None
    if o.name == "BinaryOperatorExpression" and f.get("m_binaryOperator") in COMPARE and len(kids) == 2 and None not in kids:
        return ("cmp", f["m_binaryOperator"], *kids)
    if o.name == "FunctionExpression" and f.get("m_function") in FUNCTIONS and kids and None not in kids:
        return ("fn", FUNCTIONS[f["m_function"]], kids)
    return None


def formulas(recs, d):
    """{parameter caption: formula tree} of a family document's parameters set by formula."""
    key = (id(recs), d.family_id)
    if key not in _FORMULAS:
        out = {}
        g = recs.graph(d.family_id)
        for j, o in enumerate(g.objects if g is not None else ()):
            if o.name != "FamilyParams":
                continue
            for e in o.fields.get("m_params", []):
                ptr = e.get("m_oExpression")
                if getattr(ptr, "token", 0) == 0:
                    continue
                cap = _caption(recs, objgraph.ref(e.get("m_paramId")))
                tree = _formula(recs, g, g.target(j, ptr))
                if cap and tree is not None:
                    out[cap] = tree
        _FORMULAS[key] = out
    return _FORMULAS[key]


_FORMULAS = {}


def _evaluate(tree, values):
    kind = tree[0]
    if kind in ("num", "str"):
        return tree[1]
    if kind == "param":
        if values.get(tree[1]) is None:
            raise _Unknown(tree[1])
        return values[tree[1]]
    if kind == "cmp":
        a, b = _evaluate(tree[2], values), _evaluate(tree[3], values)
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            return int(COMPARE[tree[1]](round(a, 9), round(b, 9)))
        return int(COMPARE[tree[1]](a, b))
    name, args = tree[1], tree[2]
    if name == "if" and len(args) == 3:
        return _evaluate(args[1] if _evaluate(args[0], values) else args[2], values)
    if name == "and":
        return int(all(_evaluate(a, values) for a in args))
    if name == "or":
        return int(any(_evaluate(a, values) for a in args))
    raise _Unknown(name)


def evaluated(recs, d, values):
    """An instance's values with its family's formulas worked out from them (a few passes, for
    formulas of formulas); a formula not read, or needing a value not known, keeps the stored."""
    out = dict(values)
    trees = formulas(recs, d)
    for _ in range(3):
        for cap, tree in trees.items():
            try:
                out[cap] = _evaluate(tree, out)
            except (_Unknown, TypeError):
                pass
    return out


def associated(recs, iid, host_values, symbol=None):
    """A nested instance's parameters its host family's parameters drive
    (FamilyParametrizedElemParamsCell: m_elemPropId, a parameter of the nested family, set from
    m_famParamId, the host's): {caption: the host's value}. A type parameter's is kept by the
    instance's type (`symbol`, else its master symbol), not by the instance: the "PD" of a
    presence detector's symbol is switched on so."""
    g = recs.graph(iid)
    if g is None:
        return {}
    kind = recs.graph(symbol if symbol is not None else objgraph.ref(g.objects[0].fields.get("m_masterSymbolId")))
    out = {}
    for o in (*(kind.objects if kind is not None else ()), *g.objects):
        if o.name != "FamilyParametrizedElemParamsCell":
            continue
        for e in o.fields.get("m_paramDrivenData", []):
            prop = (e.get("m_elemPropId") or {}).get("m_id", {}).get("m_id64")
            if prop is None or prop < 0:
                continue
            mine, theirs = _caption(recs, prop), _caption(recs, objgraph.ref(e.get("m_famParamId")))
            if mine and theirs in host_values:
                out[mine] = host_values[theirs]
    return out


def _nested(path, docs, recs, owner, m, fam, vis, values, vis_of):
    """The family instances a title block's family places (a key plan, a north arrow, scale
    bars): those its instance's Yes/No values leave visible, each through the title block's
    transform and its own, drawn as sheet annotations are."""
    import numpy as np
    tr = instance_transforms(path)
    out = []
    for i in recs.of(("FamilyInstance",), docs[fam].members):
        sub, own = nested_values(recs, i, values)
        if i not in tr or sub not in docs or sub == fam or not _shown(vis, values, i):
            continue
        if sub not in vis_of:
            vis_of[sub] = visibility(recs, docs[sub])
        own = evaluated(recs, docs[sub], own)
        texts = [_labelled(recs, t, own) for t in family_texts(path, sub) if _shown(vis_of[sub], own, t.element_id)]
        curves = _visible_curves(path, docs, recs, sub, vis_of[sub], own, vis_of)
        if texts or curves:
            out.append((owner, np.asarray(m) @ tr[i], curves, texts, element_id(recs.fields(sub).get("m_categoryId")), None))
    return out


def _variant_texts(path, recs, iid):
    """The text notes of an instance's own type variant (InstanceInfo.m_symbolId: its
    TextNoteData and RtfData), which hold what an instance's parameters make of a family's text: a
    label whose text each instance sets. The family document has no element for them."""
    g = recs.graph(iid)
    info = next((o for o in g.objects if o.name == "InstanceInfo"), None) if g is not None else None
    sid = objgraph.ref(info.fields.get("m_symbolId")) if info is not None else None
    return list(_symbol_texts(str(path), sid))


@memory.per_file
def _variant_labels(path, sid):
    """Where a type variant's own labels stand ([(x, y)], its TagNoteData's m_orig, family feet):
    those Revit prints for its values. Empty where it holds none or is not read."""
    recs = records(path)
    g = recs.graph(sid) if sid is not None and recs.cls(sid) == "FamilySymbol" else None
    if g is None:
        return []
    flip = -1.0 if g.objects[0].fields.get("m_mirrored") else 1.0  # stored mirrored (_saved_own)
    return [(o.fields["m_orig"][0], flip * o.fields["m_orig"][1]) for o in g.objects if o.name == "TagNoteData"]


def _printed_label(t, held):
    """Whether a family's label is one of its variant's (_variant_labels). A family's second label
    its document shows, with no parameter to hide it, no variant holds: a panel symbol's, 52
    points to its right, which Revit's prints of an MEP model do not have. The other 250 labels
    three models' documents show are held, at the same place."""
    return t.param is None or not held or any(abs(x - t.origin[0]) < SAME_LABEL_FT and abs(y - t.origin[1]) < SAME_LABEL_FT
                                              for x, y in held)


SAME_LABEL_FT = 5e-4


@memory.per_file
def _symbol_texts(path, sid):
    """_variant_texts of a type variant, read once (an MEP model's 5,200 annotation
    instances read their 1,238 variants' again: 1.0 s)."""
    from . import titleblock
    recs = records(path)
    sg = recs.graph(sid) if recs.cls(sid) == "FamilySymbol" else None
    if sg is None or not any(o.name == "TextNoteData" for o in sg.objects):
        return []
    out = []
    for t in titleblock.read_symbol(sid, sg).texts:
        if not t.lines:
            continue
        bx, by = t.base
        out.append(FamilyText((*t.origin[:2], 0.0), (-by, bx, 0.0), (bx, by, 0.0), t.lines, t.size_pt, t.family,
                              t.flags, None, colour=_type_colour(path, recs, t.type_id), width_factor=_width_factor(recs, t.type_id),
                              width_ft=t.width or None))
    return out


VIEW_DETAIL_NUMBER, VIEW_TITLE = -1005201, -1005203  # a view title's labels: the detail number, the title


def view_title(path, symbol_id):
    """(curves, texts) of a viewport type's view title family (its m_familyTagId, a FamilySymbol),
    in family feet about the title's origin, the viewport's label origin; None where its family
    document is not read. From view_titles, which the print reads before its sheet processes start."""
    titles = view_titles(path)
    return titles[symbol_id] if symbol_id in titles else _view_title(path, symbol_id)


def _view_titles(path):
    """{title family symbol: _view_title} of every viewport type's (ViewportAttributes
    m_familyTagId): read in each sheet's process, the family documents behind them were built
    there again, 3.4 to 4.1 s in each of five of an MEP model's."""
    out = {}
    for _eid, g in objgraph.elements(path, ("ViewportAttributes",)):
        sid = objgraph.ref(g.objects[0].fields.get("m_familyTagId"))
        if sid is not None and sid >= 0 and sid not in out:
            out[sid] = _view_title(path, sid)
    return out


view_titles = _disk("view_titles", _view_titles)


@functools.cache
def _view_title(path, symbol_id):
    recs = records(path)
    fam = objgraph.ref(recs.fields(symbol_id).get("m_familyId")) if symbol_id is not None and recs.cls(symbol_id) == "FamilySymbol" else None
    if fam is None or fam not in documents(path):
        return None
    texts = family_texts(path, fam)
    if not texts:
        return None
    return [list(c) for c in composed(path, fam)], texts


def view_title_texts(texts, values):
    """A view title's texts with its labels' values (values(param), "" for none): a label
    without a value is left out."""
    out = []
    for t in texts:
        if t.param is None:
            out.append(t)
            continue
        value = values(t.param)
        if value:
            out.append(dataclasses.replace(t, lines=[(str(value), *t.lines[0][1:])] if t.lines else [(str(value), False, False)]))
    return out


def _labelled(recs, t, values):
    """A label showing its family parameter's value where the instance has one (the text it was
    drawn with in the family, else): each of its parameters' where it shows several (a speaker's
    "SP" over its "3")."""
    if t.param is None or not t.lines:
        return t
    if t.parts:
        from . import titleblock
        said = {p.param: values.get(_caption(recs, p.param)) for p in t.parts}
        if all(isinstance(v, str) for v in said.values()):
            return dataclasses.replace(t, lines=[(line, *t.lines[0][1:]) for line in titleblock.label_lines(t.parts, said.get)])
    value = values.get(_caption(recs, t.param))
    if value == 0 and any(o.name == "ParamDefString" for o in recs.graph(t.param).objects):
        value = ""  # a text parameter left empty (transformers without their "N/C")
    if value is None or isinstance(value, (int, float)):
        return t
    return dataclasses.replace(t, lines=[(str(value), *t.lines[0][1:])])


def _homogeneous(ps):
    """Points (n, 3) with a column of ones, as np.c_[ps, ones] makes them, without its indexing
    machinery (half of placing an MEP model's 16,866 nested annotation curves)."""
    import numpy as np
    a = np.array(ps)
    if a.ndim != 2 or a.shape[1] != 3:
        return np.c_[a, np.ones(len(ps))]
    return np.hstack((a, np.ones((len(a), 1))))


def _line_based(recs, i):
    """Whether a family instance is placed along a line (CurveBasedFamInstCurveDriver)."""
    g = recs.graph(i)
    return g is not None and any(o.name == "CurveBasedFamInstCurveDriver" for o in g.objects)


EQUAL = 0x80  # LinearDimString.m_flags: its segments are held equal (EQ)


def _dimensions(recs, d):
    """What holds a family document's sizes, by axis (0 x, 1 y): [(the coordinates its dimension
    measures between, [the parameter labelling each segment, or None], held equal)], of the
    LinearDimStrings along that axis that have a label (m_ArrSegInfo m_paramId) or are held equal.
    Kept in `recs`."""
    held = recs.sizes.get(d.family_id)
    if held is not None:
        return held
    out = ([], [])
    for i in recs.of(("LinearDimString",), d.members):
        g = recs.graph(i)
        line = next((o for o in g.objects if o.name == "GLine"), None) if g is not None else None
        if line is None:
            continue
        f, along = g.objects[0].fields, line.fields["m_dirVec"]
        axis = next((a for a in (0, 1) if abs(along[a]) > 1 - 1e-6), None)
        names = [_caption(recs, k) if (k := objgraph.ref(seg.get("m_paramId"))) is not None else None for seg in f.get("m_ArrSegInfo") or []]
        equal = bool(f.get("m_flags", 0) & EQUAL)
        if axis is not None and (equal or any(names)):
            out[axis].append(([_at(q[axis]) for q in f.get("m_refPnts") or []], names, equal))
    recs.sizes[d.family_id] = out
    return out


def _at(v):
    """A coordinate as the dimensions' ends and the lines on them share it."""
    return round(float(v), 6) + 0.0


def _sized(recs, d, values):
    """A family's points at the sizes its instance's `values` ask for, as a function of a point: its
    labelled dimensions take their parameters' lengths, those held equal stay equal, the origin
    stays, and what they measure moves as little as that allows (least squares); a point on none
    of them keeps its place. None where nothing moves, or they cannot all be met.

    Checked on the type variants whose curves Revit saved, against the lines it regenerated: of
    those this moves, 58 of 80 are right in one MEP model and 1,642 of 2,883 in another, and all had
    been wrong; no line that was right moves."""
    import numpy as np
    moves = []
    for dims in _dimensions(recs, d):
        nodes = sorted({0.0}.union(*(ends for ends, _names, _equal in dims)))
        col = {n: k for k, n in enumerate(nodes)}
        rows, want = [[(0.0, 1.0)]], [0.0]
        for ends, names, equal in dims:
            for a, b, name in zip(ends, ends[1:], names):
                v = values.get(name) if name is not None else None
                if isinstance(v, (int, float)) and v > 0 and a != b:
                    rows.append([(max(a, b), 1.0), (min(a, b), -1.0)])
                    want.append(float(v))
            if equal:
                for a, b, c in zip(ends, ends[1:], ends[2:]):
                    rows.append([(a, 1.0), (b, -2.0), (c, 1.0)])
                    want.append(0.0)
        m = np.zeros((len(rows), len(nodes)))
        for k, row in enumerate(rows):
            for n, c in row:
                m[k, col[n]] += c
        at = np.array(nodes)
        short = np.array(want) - m @ at
        if np.abs(short).max() < 1e-6:
            moves.append({})
            continue
        to = at + np.linalg.lstsq(m, short, rcond=None)[0]
        if np.abs(m @ to - want).max() > 1e-5:
            return None
        moves.append(dict(zip(nodes, to.tolist())))
    if not any(moves):
        return None
    mx, my = moves
    return lambda p: (mx.get(_at(p[0]), p[0]), my.get(_at(p[1]), p[1]), *p[2:])


STRAIGHT_RING = 12  # a region's ring of more points has an arc in it, whose points no dimension measures


def _along(rings, sample, own):
    """The `rings` of a line-based family's region as long as an instance: its document has them on
    its `sample` line, and the instance's regenerated curves `own` give its own length, both along
    x. A point keeps its distance from the end it is nearer (the pipes of an MEP model's schematics
    have a mask 1 mm either side of a 1,200 mm line, and are 33 to 55 mm long: Revit's prints break
    the level lines under them 2 mm wide). None where either has no length."""
    xs, to = ([p[0] for c in curves for p in c] for curves in (sample, own))
    if not xs or not to or max(xs) - min(xs) < 1e-9 or max(to) - min(to) < 1e-9:
        return None
    lo, hi, at, end = min(xs), max(xs), min(to), max(to)
    return [[(at + x - lo if x - lo < hi - x else end + x - hi, *rest) for x, *rest in ring] for ring in rings]


def _visible_curves(path, docs, recs, fam, vis, values, vis_of=None, depth=0, own=None, along=False):
    """An annotation family's curves, less the elements its instance's values hide; each nested
    family's likewise, by its own instance's values and those its host's parameters drive into
    it (the masking region a breaker symbol nests: its reference lines never shown); `vis_of`
    holds each family's visibility once worked out; `own`, the family's own curves where Revit's
    regenerated ones are known (_saved_own), stands for its document's; `along`: it is placed along
    a line, and its masks and solid regions are made as long as `own` (_along).

    A nested line-based family (its instance driven by a CurveBasedFamInstCurveDriver) is left
    out: its length is its host's, which its document does not hold, so drawn from there it kept
    the length it was saved at (an MEP model's drainage schematic: 725 such lines, each 37 mm pipe
    run drawn 3.94 ft long across its sheet). Its host's own regenerated curves draw it; a type
    variant's graphics hold no nested symbols (none of 2,352 nested instances in two MEP models'
    annotation families), so the other nested families are drawn from their documents still, at the
    sizes their values ask for (_sized)."""
    d = docs[fam]
    out = []
    sized = _sized(recs, d, values) if own is None or d.fills and not along else None
    for rid, rings, colour in d.fills:  # under the family's own lines
        if _shown(vis, values, rid):
            if along:
                rings = _along(rings, [c.points for c in d.curves], own)
                if not rings:
                    continue
            elif sized is not None and all(len(ring) <= STRAIGHT_RING for ring in rings):
                rings = [[sized(p) for p in ring] for ring in rings]
            pts = Styled(rings[0])
            pts.fill, pts.rings = colour, rings
            out.append(pts)
    out += list(own) if own is not None else []
    for c in d.curves if own is None else ():
        if _shown(vis, values, c.element_id):
            pts = Styled([sized(p) for p in c.points] if sized is not None and len(c.points) == 2 else c.points)
            pts.style = getattr(c, "style", None)
            out.append(pts)
    if depth > 4:
        return out
    vis_of = {} if vis_of is None else vis_of
    tr = instance_transforms(path)
    for i in recs.of(("FamilyInstance",), d.members):
        nested, own = nested_values(recs, i, values)
        if i not in tr or nested not in docs or nested == fam or not _shown(vis, values, i) or _line_based(recs, i):
            continue
        if nested not in vis_of:
            vis_of[nested] = visibility(recs, docs[nested])
        own = evaluated(recs, docs[nested], own)
        place = lambda ps, t=tr[i]: list(map(tuple, (_homogeneous(ps) @ t.T)[:, :3]))
        for pts in _visible_curves(path, docs, recs, nested, vis_of[nested], own, vis_of, depth + 1):
            w = Styled(place(pts))
            w.style = getattr(pts, "style", None)
            w.fill = getattr(pts, "fill", None)
            if w.fill is not None:
                w.rings = [place(r) for r in pts.rings]
            out.append(w)
    return out
