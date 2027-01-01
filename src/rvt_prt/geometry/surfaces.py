"""The solid colours of a view in the Consistent Colors visual style, where every surface prints in
its material's colour, unlit.

Decoded (an MEP model's 61 printed sheets):
- a view's ViewDisplayMgr m_model.m_surfaces is its visual style, numbered as the public API's
  DisplayStyle: 1 Wireframe, 2 Hidden Line (every Snowdon HVAC and test02 view), 7 Consistent
  Colors (FlatColors; that model's plans);
- MaterialElem -> Material: m_color (0x00BBGGRR, the shading colour), m_transparency (0 to 1);
- a surface's material: its MEP system type's (SystemOverrides m_oGMaterialOverrider ->
  GMaterialOverrider m_materialId), over the family's own (square bends whose family has a grey
  one print their system's blue); else its Face's m_renderStyleId (the family's material, by its
  parameter or picked); where that is By Category (-1), its category's (the GStyle
  m_materialElemId of the category's own GStyleElem), else Revit's grey (127, 127, 127), the
  colour of the material "Default".
Of the plant on that model's roof plan, ducts and fittings print the colours of their system
types' materials and equipment its family's; a material 0.4 transparent prints 0.6 of its colour
over the paper (112, 156, 140 as 169, 195, 185), and one wholly transparent (a clearance zone)
fills nothing.

Over its colour a surface prints its material's surface pattern (Material m_surfacePatternId, in
m_surfacePatternColor) where that is a drafting one (FillPattern m_fpTarget 0: sized on paper), also
where the material is transparent or the view leaves the surface unfilled. Its lines are square to
the sheet and start from the model's origin, as a cut pattern's (on eight sheets the clearance
zones' cross-hatch lies within 0.13 points of it, its lines 8.50 points apart). A model pattern,
sized and turned with the surface, is not drawn.

Shaded and Realistic views are lit, which is not decoded: they are drawn as hidden line views.
"""
import functools

import numpy as np

from ..core import objgraph

FLAT_COLOURS = 7
DEFAULT = (127 / 255, 127 / 255, 127 / 255)
MODULES = ("surfaces", "systems", "pens", "objgraph", "registry", "container")


def _cached(name, modules=MODULES):
    def wrap(fn):
        @functools.cache
        def read(path):
            from ..core import diskcache
            return diskcache.cached(path, name, modules, lambda: fn(path))
        read.__doc__ = fn.__doc__
        return read
    return wrap


@_cached("flat_views")
def flat_views(path):
    """The ids of the views (and view templates) in the Consistent Colors style."""
    out = set()
    for eid, g in objgraph.elements(path, ("DBView*",)):
        d = next((o.fields for o in g.objects if o.name == "ViewDisplayMgr"), None)
        if d and (d.get("m_model") or {}).get("m_surfaces") == FLAT_COLOURS:
            out.add(eid)
    return frozenset(out)


@_cached("material_colours")
def materials(path):
    """{MaterialElem id: (rgb, its transparency 0 to 1)}."""
    out = {}
    for eid, g in objgraph.elements(path, ("MaterialElem",)):
        m = next((o.fields for o in g.objects if o.name == "Material"), None)
        c = m.get("m_color") if m else None
        if isinstance(c, int) and 0 <= c <= 0xFFFFFF:
            out[eid] = tuple((c >> s & 255) / 255 for s in (0, 8, 16)), min(max(m.get("m_transparency") or 0.0, 0.0), 1.0)
    return out


@_cached("surface_patterns", (*MODULES, "patterns"))
def surface_patterns(path):
    """{MaterialElem id: (rgb, [patterns.Grid])} of the materials with a drafting surface pattern of
    lines."""
    from ..elements.patterns import Grid
    drafting = {}
    for eid, g in objgraph.elements(path, ("FillPatternElem",)):
        fp = next((o.fields for o in g.objects if o.name == "FillPattern"), None)
        grids = [Grid(o.fields["m_angle"], tuple(o.fields["m_origin"]), *o.fields["m_deltas"][:2], tuple(o.fields.get("m_segs", ())))
                 for o in g.objects if o.name == "FillGrid"]
        if fp and grids and fp.get("m_fpTarget") == 0:
            drafting[eid] = grids
    out = {}
    for eid, g in objgraph.elements(path, ("MaterialElem",)):
        m = next((o.fields for o in g.objects if o.name == "Material"), None)
        pid, c = (objgraph.ref(m.get("m_surfacePatternId")), m.get("m_surfacePatternColor")) if m else (None, None)
        if pid in drafting and isinstance(c, int) and 0 <= c <= 0xFFFFFF:
            out[eid] = tuple((c >> s & 255) / 255 for s in (0, 8, 16)), drafting[pid]
    return out


def on_paper(rgb, clear):
    """A colour `clear` (0 to 1) transparent over white paper; None where it is wholly so."""
    return None if clear > 0.99 else tuple(1 - (1 - c) * (1 - clear) for c in rgb)


@_cached("system_materials")
def system_materials(path):
    """{MEP system id: its type's material id}, of the types that set one."""
    from ..model import systems
    of = {}
    for eid, g in objgraph.elements(path, systems.TYPE_CLASSES):
        for o in g.objects:
            if o.name == "GMaterialOverrider" and (mid := objgraph.ref(o.fields.get("m_materialId"))) is not None:
                of[eid] = mid
    return {sid: of[t] for sid, t in systems.read(path)["systems"].items() if t in of}


@_cached("category_materials")
def category_materials(path):
    """{BuiltInCategory id: the material Object Styles gives it}."""
    out = {}
    for _eid, g in objgraph.elements(path, ("GStyleElem",)):
        f = g.objects[0].fields
        style = next((o.fields for o in g.objects if o.name == "GStyle"), None)
        mid = objgraph.ref(style.get("m_materialElemId")) if style else None
        if mid is not None and objgraph.ref(f["m_ownerId"]) is None and f["m_gstyleType"] == 1:
            out[f["m_categoryId"]["m_id"]["m_id64"]] = mid
    return out


@_cached("face_materials", (*MODULES, "savedgraphics", "gelements", "families"))
def _faces(path):
    """{(symbol id, primitive index): the material id of the solid's faces (None: By Category),
    or, where they have several, [(material id, triangles (k, 3, 3) in the symbol's coordinates)]}
    of the saved graphics' solids."""
    from ..elements import savedgraphics as sg
    link, out = sg.Link(path), {}
    for sym, prims in sg.load(path).prims.items():
        for i, p in enumerate(prims):
            if p.kind != "solid" or not p.solid:
                continue
            of, gi, m = p.solid
            g = link.graph(of)
            by = {}
            for fi in sg._faces(g, gi):
                by.setdefault(objgraph.ref(g.objects[fi].fields.get("m_renderStyleId")), []).append(fi)
            if len(by) < 2:
                out[sym, i] = next(iter(by), None)
                continue
            parts, surfaces = [], {}
            for mid, fis in by.items():
                tris = []
                for fi in fis:
                    try:
                        got = sg._face_triangles(g, fi, surfaces)
                    except (ValueError, KeyError, IndexError, ZeroDivisionError):
                        continue
                    if got is not None and len(got[1]):
                        tris.append(sg._apply(m, got[0])[got[1]])
                if tris:
                    parts.append((mid, np.concatenate(tris).astype(np.float32)))
            out[sym, i] = parts
    return out


def areas(parts):
    """[(area in plan, material)] of [(material, triangles (k, 3, 3))], in the order to paint them:
    from the lowest triangle to the highest, neighbours in one material as one area, so that a
    panel's frame does not cover the glass that lies over its back."""
    import shapely
    parts = [(m, t) for m, t in parts if len(t)]
    if not parts:
        return []
    names = [m for m, _t in parts]
    tris = np.concatenate([t for _m, t in parts]).astype(np.float64)
    of = np.repeat(np.arange(len(parts)), [len(t) for _m, t in parts])
    e, f = tris[:, 1, :2] - tris[:, 0, :2], tris[:, 2, :2] - tris[:, 0, :2]
    flat = np.abs(e[:, 0] * f[:, 1] - e[:, 1] * f[:, 0]) > 1e-9  # an upright face covers nothing
    tris, of = tris[flat], of[flat]
    if not len(tris):
        return []
    order = np.argsort(np.round(tris[:, :, 2].mean(axis=1), 4), kind="stable") if len(names) > 1 else np.arange(len(tris))
    tris, of = tris[order], of[order]
    rings = np.concatenate([tris[:, :, :2], tris[:, :1, :2]], axis=1)
    polys = shapely.polygons(rings)
    out = []
    for run in np.split(np.arange(len(of)), np.flatnonzero(np.diff(of)) + 1):
        area = shapely.union_all(polys[run], grid_size=1e-4)
        if not area.is_empty:
            out.append((area, names[of[run[0]]]))
    return out


class Paint:
    """The areas a view fills for the host's elements, worked out as they are asked for."""

    def __init__(self, path, symbols, systems):
        self.symbols, self.systems = symbols, systems  # {element id: system id}
        self.colours, self.by_system = materials(path), system_materials(path)
        self.by_category, self.faces = category_materials(path), _faces(path)
        self.patterns = surface_patterns(path)
        self._kept = {}

    def surface(self, material, tag, category, clear=None):
        """(rgb, pattern) of a surface of an element: its system type's, else its material's, else its
        category's, else Revit's grey, as transparent as it is or as the view's filters have it
        (`clear`); None where it is wholly so. The pattern
        is the material's (surface_patterns), None without."""
        for mid in (self.by_system.get(self.systems.get(tag)), material, self.by_category.get(category)):
            if mid is not None and mid in self.colours:
                rgb, own = self.colours[mid]
                return on_paper(rgb, own if clear is None else clear), self.patterns.get(mid)
        return on_paper(DEFAULT, clear or 0.0), None

    def of(self, item, v, cut, overhead=None, clear=None):
        """[(area in model XY, rgb, pattern)] of a linkgeom Item in a plan cut at `cut`, from the
        lowest: `surface`'s, where it has either."""
        saved = self.symbols.saved
        hit = saved.instances.get(item.tag) if saved is not None else None
        if hit is None or hit[0] not in saved.prims:
            tris = np.asarray(item.verts, float)[np.asarray(item.faces).reshape(-1, 3)] if len(item.faces) else np.zeros((0, 3, 3))
            got = areas([(None, _below(tris, cut, overhead))])
            at = (0.0, 0.0)
        else:
            sym, m = hit
            M = self.symbols.place @ m
            R, T = M[:3, :3], M[:3, 3]
            Ri = np.linalg.inv(R)
            up, right = Ri @ np.array([0.0, 0.0, 1.0]), Ri @ np.asarray(v.view_basis[0], float)
            up, right = up / np.linalg.norm(up), right / np.linalg.norm(right)
            level = (cut - T[2]) / R[2, 2] if abs(abs(R[2, 2]) - 1) < 1e-6 else None
            at = (T[0], T[1])
            # a type's areas are the same wherever it stands at one height and turn
            key = (sym, v.detail_level, tuple(np.round(R, 5).ravel().tolist()), tuple(np.round(right, 4).tolist()), round(cut - T[2], 3),
                   None if overhead is None else round(overhead - T[2], 3))
            got = self._kept.get(key)
            if got is None:
                parts = []
                zs = saved._points(sym) @ R[2] + T[2]
                through = bool(len(zs) and zs.min() < cut < zs.max())
                for conds, kind, _local, i in saved._selected(sym, up, right, v.detail_level, level, False):
                    if kind != "solid" or not through and any(c[0] == "dir" and c[1] in (6, 7) for c in conds):
                        continue  # a cut representation fills nothing uncut: an MEP model's downlights print unfilled
                    faces = self.faces.get((sym, i))
                    if not isinstance(faces, list):
                        mesh = saved.meshes.get((sym, i))
                        faces = [(faces, mesh[0][mesh[1]])] if mesh is not None and len(mesh[1]) else []
                    parts += [(mid, _below(t.astype(np.float64) @ R.T + (0.0, 0.0, T[2]), cut, overhead)) for mid, t in faces]
                got = self._kept[key] = areas(parts)
        from shapely.affinity import translate
        out = []
        for area, mid in got:
            rgb, pattern = self.surface(mid, item.tag, item.category, clear)
            if rgb is not None or pattern is not None:
                out.append((translate(area, *at) if at != (0.0, 0.0) else area, rgb, pattern))
        return out


def _below(tris, cut, overhead):
    """The triangles a plan looks down on: those that reach below its cut plane, or, of a category
    it draws above it, below `overhead`."""
    return tris[tris[:, :, 2].min(axis=1) <= (cut if overhead is None else max(cut, overhead)) + 1e-6] if len(tris) else tris


@functools.lru_cache(maxsize=2)
def paint(path, symbols):
    """The host's Paint, once a process; called before the sheet processes fork, for its caches."""
    from ..model import systems
    return Paint(path, symbols, systems.element_systems(path))
