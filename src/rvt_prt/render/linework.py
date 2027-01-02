"""Model linework in a viewport: the host's footprints, linked models' and the host's plan lines
(linkgeom), sections and elevations (sections.py), each line in its pen, cut patterns hatched."""
import math

import numpy as np

from .. import pdf
from ..model import options, pens, phases, worksets
from . import layers, state, viewlines
from .primitives import PT, _clip_to_rect


def band(elevation):
    """A plan without a decoded view range: from its level to the next level above."""
    above = [z for z in state.STOREYS_FT.values() if z > elevation + 0.5]
    return elevation - 0.5, (min(above) if above else elevation + 20)


def draw_model_3d(page, v, footprints):
    """A 3D view as an orthographic projection with the view's camera (DBView m_origin, m_horzDir,
    m_vertDir, m_viewDir), far to near: ducts as strokes as wide as their diameter, other elements
    as their projected box filled white with a coloured outline (a painter's hidden-line), within
    the viewport's frame (unclipped, one box of Golden Nugget's 3D view, far off, whited out its
    sheet's title block)."""
    from shapely.geometry import LineString, MultiPoint
    from shapely.geometry import box as sbox
    from ..geometry import model2d
    if not v.camera:
        return 0
    o, hx, vy, vd = v.camera
    H = page.rect.height
    frame = sbox(v.frame[0] * PT, H - v.frame[3] * PT, v.frame[2] * PT, H - v.frame[1] * PT) if v.frame else None
    dot = lambda p, a: (p[0] - o[0]) * a[0] + (p[1] - o[1]) * a[1] + (p[2] - o[2]) * a[2]
    sheet = lambda p: pdf.Point((v.offset[0] + v.scale * dot(p, hx)) * PT, H - (v.offset[1] + v.scale * dot(p, vy)) * PT)
    items = []
    for fp in in_view(footprints, v, phase=False):
        if fp.path3d:
            depth = sum(dot(p, vd) for p in fp.path3d) / len(fp.path3d)
            items.append((depth, fp, "path"))
        elif fp.box3d:
            lo, hi = fp.box3d
            centre = tuple((lo[i] + hi[i]) / 2 for i in range(3))
            items.append((dot(centre, vd), fp, "box"))
    items.sort(key=lambda t: t[0])  # the view direction points to the viewer: far first
    ops = []  # one content stream for the view (pdf.polyline_ops: what a Shape each wrote)
    for _depth, fp, kind in items:
        rgb = model2d.colour(fp)
        if kind == "path":
            pts = [sheet(p) for p in fp.path3d]
            parts = [pts]
            if frame is not None:
                line = LineString([(p.x, p.y) for p in pts]).intersection(frame)
                parts = [[pdf.Point(x, y) for x, y in g.coords] for g in getattr(line, "geoms", [line])
                         if g.geom_type == "LineString" and not g.is_empty]
                if not parts:
                    continue
            w = max(fp.width * v.scale * PT, 0.6)
            ops.append(pdf.polyline_ops(page, [[(q.x, q.y) for q in part] for part in parts], rgb, w, cap=1))
        else:
            lo, hi = fp.box3d
            corners = [(x, y, z) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
            hull = MultiPoint([(p.x, p.y) for p in map(sheet, corners)]).convex_hull
            if frame is not None and hull.geom_type == "Polygon" and not frame.contains(hull):
                hull = hull.intersection(frame)
            if hull.geom_type != "Polygon" or hull.is_empty:
                continue
            ops.append(pdf.polyline_ops(page, [list(hull.exterior.coords)], rgb, 0.4, fill=(1, 1, 1), close=True))
    if ops:
        pdf.stroke_raw(page, "".join(ops))
    return len(items)


def draw_model(page, v, footprints):
    """Footprints in the viewport's band, in view coordinates, clipped to its crop, on the sheet."""
    from shapely.affinity import affine_transform
    from shapely.geometry import box as sbox
    from ..geometry import model2d
    if not (v.crop and v.view_basis and v.view_origin):
        return 0
    (bx, by, _bz), o = v.view_basis, v.view_origin
    if abs(bx[2]) > 1e-6 or abs(by[2]) > 1e-6:
        return 0  # not a plan
    if v.view_range:
        bottom, _col, _cut, depth, top = v.view_range
        lo, hi = min(bottom, depth), top
    else:
        lo, hi = band(state.STOREYS_FT.get(v.view_name, o[2]))
    # model -> view: ((p - o) . bx, (p - o) . by); view -> sheet: offset + scale * view
    a, b, d, e = bx[0], bx[1], by[0], by[1]
    xoff = -(o[0] * bx[0] + o[1] * bx[1])
    yoff = -(o[0] * by[0] + o[1] * by[1])
    crop = sbox(*v.crop)
    H = page.rect.height
    n = 0
    shapes, marks = {}, []
    to_view, to_page = [a, b, d, e, xoff, yoff], [v.scale * PT, 0, 0, -v.scale * PT, v.offset[0] * PT, H - v.offset[1] * PT]
    for fp in in_view(footprints, v, phase=False):
        if fp.saved or not model2d.in_band(fp, lo, hi):
            continue
        g = affine_transform(fp.shape, to_view).intersection(crop)
        if g.is_empty:
            continue
        n += 1
        g = affine_transform(g, to_page)
        for shape, rgb, width, filled in own_marks(fp, v, hi):
            shape = affine_transform(affine_transform(shape, to_view).intersection(crop), to_page)
            marks += [(part, rgb, width, filled) for part in getattr(shape, "geoms", [shape]) if not part.is_empty]
        if fp.strokes:
            continue
        shapes.setdefault((model2d.colour(fp), model2d.width_pt(state.PEN_PATH, fp, v.scale)), []).append(g)
    ops = []  # a Shape's operators per colour and width (pdf.polyline_ops), in one content stream
    for (rgb, width), geoms in shapes.items():
        parts = [list(poly.exterior.coords) for g in geoms for poly in getattr(g, "geoms", [g])
                 if poly.geom_type == "Polygon" and len(poly.exterior.coords) > 2]
        ops.append(pdf.polyline_ops(page, parts, rgb, width, close=True))
    for part, rgb, width, filled in marks:
        if filled and part.geom_type == "Polygon":
            ops.append(pdf.polyline_ops(page, [list(part.exterior.coords)], None, fill=rgb, close=True))
        elif part.geom_type == "LineString":
            ops.append(pdf.polyline_ops(page, [list(part.coords)], rgb, width))
    if any(ops):
        pdf.stroke_raw(page, "".join(ops))
    return n


def own_marks(fp, v, top):
    """[(shape in model XY, rgb, width, filled)] of an upright duct's symbol (model2d.riser_mark):
    lines in its system's colour, a fill in the rise style's; or of a flex duct's corrugations."""
    from shapely.geometry import LineString, Polygon
    from ..geometry import model2d
    if fp.strokes:
        width = model2d.width_pt(state.PEN_PATH, fp, v.scale)
        return [(LineString(s), model2d.colour(fp), width, False) for s in fp.strokes]
    mark = model2d.riser_mark(fp, *v.view_basis[:2], top, v.reflected)
    if mark is None or mark[2] in state.HIDDEN.get(v.view_id, ()):
        return []
    lines, ring, category = mark
    path = state.PEN_PATH
    if ring:
        rgb = (pens.category_colours(path).get(category, {}).get(pens.PROJECTION) if path else None) or RISE_GREEN
        return [(Polygon(ring), rgb, 0.0, True)]
    width = (pens.category_width_pt(path, category, pens.PROJECTION, v.scale) if path else None) or LINK_PROJ_PT
    return [(LineString(line), model2d.colour(fp), width, False) for line in lines]


RISE_GREEN = (0.0, 127 / 255, 0.0)  # Revit's own rise style, where the file has none


def halftone(colour):
    """A colour in Revit's halftone, a third of its strength: black prints 0xAAAAAA, pure green
    0xAAFFAA (an MEP model's grids and walls)."""
    return tuple(1 - (1 - c) / 3 for c in colour)


BLACK = (0.0, 0.0, 0.0)
HALFTONE = halftone(BLACK)
MEP_DISCIPLINES = (4, 8, 16)  # views.discipline: Mechanical, Electrical, Plumbing
# the services' own categories beside OST ids -2008000 to -2008999 (ducts, pipes, trays, wires,
# devices): Electrical Equipment, Electrical Fixtures, Lighting Fixtures, Mechanical Equipment,
# Plumbing Fixtures
MEP = frozenset({-2001040, -2001060, -2001120, -2001140, -2001160})


class Pale:
    """The model categories a view draws in halftone, of the model itself or of a linked one: those
    it lists (Viewport.halftones); every one of a link it halftones; and, in a mechanical,
    electrical or plumbing view, every one that is not a service's (MEP), so that the building is
    the background of its services. Of the elements Revit prints apart from others in the 43 such
    views of an MEP model, 93% of 3,346 generic models are pale and none of 859 services; in its
    coordination views 7 of 96. Snowdon's mechanical sheets print the walls, doors and columns of
    its links pale and 196 of 197 ducts and air terminals of the linked plumbing model not."""

    def __init__(self, v, symbols=None):
        link = getattr(symbols, "link", None)
        self.listed, self.all = v.halftones, link is not None and link in v.halftone_links
        self.background = v.discipline in MEP_DISCIPLINES

    def __contains__(self, category):
        if self.all or category in self.listed:
            return True
        return self.background and not (category in MEP or -2008999 <= (category or 0) <= -2008000)

    @property
    def building(self):
        """The ink of what names no category (a cut pattern, a stair's hidden lines): the building's."""
        return HALFTONE if self.all or self.background else BLACK


LINK_CUT_PT, LINK_PROJ_PT = 0.86, 0.24  # cut walls and projection, as printed


LINK_SYSTEM_PT = 1.3  # a linked MEP element in its system colour (as the host's ducts print)


HATCH_PT = 0.24  # cut patterns' lines (width not decoded yet: the thinnest pen as printed)


CROP_MARGIN = 3.0  # feet of the model around a plan's crop whose elements are still walked (in_crop)
_BOXES = {}  # {id(items list): (items list, plan boxes (n, 2, 2))}: each model's, worked out once


def _boxes(items):
    """The plan boxes ((n, 2, 2): min and max x, y, model feet) of a model's items, worked out once
    a list (and so before the sheets' processes fork, where they are first asked for there)."""
    hit = _BOXES.get(id(items))
    if hit is None or hit[0] is not items:
        b = np.zeros((len(items), 2, 2))
        for i, it in enumerate(items):
            if len(it.verts):
                b[i, 0], b[i, 1] = it.verts[:, :2].min(axis=0), it.verts[:, :2].max(axis=0)
        hit = _BOXES[id(items)] = (items, b)
    return hit[1]


def in_crop(items, v):
    """The items whose plan box reaches the view's crop (CROP_MARGIN around it): what lies wholly
    outside it draws nothing there, as its lines are clipped to the crop, and hides nothing inside
    it, as a plan looks straight down. Of the elements Snowdon's plans walked, 58% lay outside
    their crop, and a campus of linked models leaves most of each model outside any one view."""
    if not items or not v.crop:
        return items
    (bx, by, _bz), o = v.view_basis, v.view_origin
    b = _boxes(items)
    xs, ys = b[:, :, 0] - o[0], b[:, :, 1] - o[1]  # (n, 2): min, max
    corners_x = np.stack([xs[:, i] * bx[0] + ys[:, j] * bx[1] for i in (0, 1) for j in (0, 1)], axis=1)
    corners_y = np.stack([xs[:, i] * by[0] + ys[:, j] * by[1] for i in (0, 1) for j in (0, 1)], axis=1)
    x0, y0, x1, y1 = v.crop
    m = CROP_MARGIN
    keep = ((corners_x.max(axis=1) >= min(x0, x1) - m) & (corners_x.min(axis=1) <= max(x0, x1) + m)
            & (corners_y.max(axis=1) >= min(y0, y1) - m) & (corners_y.min(axis=1) <= max(y0, y1) + m))
    if keep.all():
        return items
    return [it for it, k in zip(items, keep) if k]


def in_view(items, v, phase=True):
    """The linkgeom Items (or, with `phase` False, Footprints) a viewport's view shows: those of
    its phase, its design options and the worksets it does not hide, but the elements it hides one
    by one (Items by `own`, the host's id: a link's element can have the same one)."""
    if phase:
        items = phases.visible(items, v.phase)
    if v.hidden_elements:
        items = [i for i in items if (i.own if phase else i.element_id) not in v.hidden_elements]
    return worksets.visible(options.visible(items, v.options), v.worksets)


def _options_key(v):
    """The design options a view shows and the worksets and elements it hides, for the keys of its
    kept linework."""
    shows = None if v.options is None else tuple(sorted(v.options))  # hashed (_SECTION_LINES)
    return shows, tuple(sorted(v.worksets or ())), tuple(sorted(v.hidden_elements))


def _placed(symbols):
    """A model's file (viewlines.stamp) and placement, for the keys of kept linework."""
    place = getattr(symbols, "place", None)
    return viewlines.stamp(getattr(getattr(symbols, "saved", None), "path", None)), None if place is None else place.tobytes().hex()


def _view_key(k, symbols, v, bottom, cut, hidden, top, filters, view_top, right, others=()):
    """What a plan view's linework of the model `k` depends on, beside the code
    (viewlines.folder): the model's file (viewlines.stamp) and placement, and the view's range,
    direction, detail level, phase and what it hides; `others` the models whose elements may hide
    it (_placed of each: a ceiling plan's)."""
    # the model by its file and placement, not its place in the list (`k`): the sheet batches
    # (render.batches) list a different set of models each
    return (*_placed(symbols), bottom, cut, sorted(hidden), top, repr(filters), view_top, right, v.detail_level, repr(v.phase), _options_key(v),
            _rounded((v.crop, v.view_origin, v.view_basis)), CROP_MARGIN, tuple(others))


def in_colours(v):
    """Whether a viewport is a plan whose elements are filled in their colours (draw_links). Not a
    ceiling plan: which surface is nearest is not worked out looking up."""
    return v.view_id in state.FLAT and not v.reflected and bool(v.view_range and v.crop) and any(
        getattr(it[2], "link", None) is None for it in state.LINK_ITEMS)


# a nested symbol's m_famElemVisibility bit for each detail level (coarse, medium, fine)
DETAIL_BITS = {1: 0x2000, 2: 0x4000, 3: 0x8000}


# whose nested symbols a floor plan shows above its cut: what it draws there (linkgeom.ABOVE_CUT), and
# lighting devices and electrical fixtures, whose own lines it does not (an MEP model's presence
# detectors, on the ceiling). Not plumbing fixtures': the floor drains over Snowdon's M100
SYMBOLS_ABOVE_CUT = frozenset({-2000014, -2000040, -2000100, -2000151, -2001000, -2001040, -2001060, -2001120,
                               -2001140, -2008000, -2008010, -2008013, -2008087, -2008126, -2008130})


def draw_devices(page, v, link_items):
    """The annotation symbols nested in the model's and its links' families (families.device_symbols) in
    a plan, over its lines: each where its instance stands and turned with it, at the size on paper its
    family has, in the detail levels it shows at; those of the instances the view shows, whose height
    reaches its range, some above the cut too (SYMBOLS_ABOVE_CUT). A ceiling plan has those of what
    rises past its cut from under its top: Snowdon's M202 a refrigerator's "REF.", and not the "DW" of
    the lower dishwasher beside it, nor those of the storey above."""
    if not (link_items and v.crop and v.view_basis and v.view_origin and v.view_range) or abs(v.view_basis[2][2]) < 0.999:
        return 0
    return sum(_draw_devices(page, v, items, symbols) for items, _patterns, symbols, _stairs in link_items
               if items and getattr(symbols, "link", None) not in v.hidden_links)


def _draw_devices(page, v, items, symbols):
    from ..elements import families
    from ..geometry import linkgeom
    from ..model import filters
    from .annotate import _draw_family
    from .primitives import to_sheet
    source = getattr(getattr(symbols, "saved", None), "path", None)
    drawn, placed = families.device_symbols(str(source)) if source is not None else ([], {})
    if not placed:
        return 0
    bottom, _col, cut, depth, view_top = v.view_range
    top = max(depth, view_top) if v.reflected else None
    hidden, off = state.HIDDEN.get(v.view_id, frozenset()), state.HIDDEN_FILTERS.get(v.view_id, ())
    pale, looks, bit = Pale(v, symbols), state.FILTER_LOOKS.get(v.view_id, ()), DETAIL_BITS.get(v.detail_level, 0xE000)
    (bx, by, _bz), n = np.asarray(v.view_basis, float), 0
    x0, y0, x1, y1 = v.crop
    for it in in_view(in_crop([i for i in items if i.tag in placed], v), v):
        if it.category in hidden or any(f.matches(it.category, it.classification, it.values) for f in off):
            continue
        zlo, zhi = it.verts[:, 2].min(), it.verts[:, 2].max()
        if v.reflected and (zhi < cut - 1e-6 or view_top is not None and zlo >= view_top - linkgeom.BEYOND_TOL):
            continue  # short of the cut, or the storey above's, which stands on the view's top
        if not linkgeom.beyond_any(zlo, zhi, cut, min(bottom, depth), top, view_top, it.category in SYMBOLS_ABOVE_CUT):
            continue
        look = filters.look(looks, it.category, it.classification, it.values)
        for m, flags, k in placed[it.tag]:
            m = symbols.place @ m
            o = m[:3, 3]
            d = o - np.asarray(v.view_origin, float)
            if not flags & bit or not (x0 <= d @ bx <= x1 and y0 <= d @ by <= y1):
                continue
            ex, ey = (np.array([m[:3, a] @ bx, m[:3, a] @ by]) for a in (0, 1))
            if min(np.hypot(*ex), np.hypot(*ey)) < 0.999:
                continue  # not lying in the view
            at = np.asarray(to_sheet(v, tuple(o))[:2], float)
            place = lambda p, at=at, ex=ex, ey=ey: tuple((at + p[0] * ex + p[1] * ey).tolist())
            curves, texts = drawn[k]
            n += _draw_family(page, place, curves, texts, it.category in pale or bool(look and look.halftone), look)
    return n


def _ducts(v, footprints, bottom, top):
    """([layer], {element id: (its area, its top)}, [(element id, ids joined, layer, fill)]) of the
    host's footprints in a plan of solid colours: draw_model's outlines, to be painted among the
    elements over and under them, and its upright ducts' symbols."""
    from ..geometry import model2d
    layers_, areas, marks = [], {}, []
    for fp in in_view(footprints, v, phase=False):
        if fp.saved or not model2d.in_band(fp, bottom, top) or fp.shape.is_empty:
            continue
        ring = np.asarray(fp.shape.exterior.coords)[:, :2]
        segs = np.asarray(fp.strokes) if fp.strokes else np.stack([ring[:-1], ring[1:]], axis=1)
        owner = (fp.element_id, "", model2d.CATEGORIES.get(fp.class_name, 0))
        layers_.append((_Segs(segs, np.zeros(len(segs), int), [owner]), model2d.width_pt(state.PEN_PATH, fp, v.scale),
                        model2d.colour(fp), None, ""))
        areas[fp.element_id] = fp.shape, fp.zmax
        for shape, rgb, width, filled in own_marks(fp, v, top) if not fp.strokes else ():
            line = np.asarray(shape.exterior.coords if filled else shape.coords)[-2:]  # a fill's: its diagonal
            marks.append((fp.element_id, fp.joined, (_Segs(line[None], np.zeros(1, int), [owner]), width or HATCH_PT, rgb, None, ""),
                          [(shape, rgb, None)] if filled else None))
    return layers_, areas, marks


def draw_links(page, v, link_items, footprints=()):
    """A linked model's plan linework for a plan viewport: elements cut by the view's cut plane
    (heavier) and those below it down to the view's bottom, the background's (Pale) in halftone,
    clipped to the crop.
    `link_items` is [(items, {material name: cut pattern grids})] per link (the link file's own
    Material.m_cutPatternId). A cut element of one material is hatched with that material's cut
    pattern, as a drafting pattern anchored at the model origin on the sheet; elements of several
    layers are not (the IFC meshes carry no layer geometry).
    In a view of solid colours (surfaces.py) the host's elements are filled in their materials',
    the `footprints` among them; draw_model leaves those out."""
    from shapely.affinity import affine_transform
    from shapely.geometry import box as sbox
    from ..geometry import linkgeom, surfaces
    if not (link_items and v.crop and v.view_basis and v.view_origin and v.view_range):
        return 0
    (bx, by, _bz), o = v.view_basis, v.view_origin
    if abs(bx[2]) > 1e-6 or abs(by[2]) > 1e-6:
        return 0
    bottom, _col, cut, depth, _top = v.view_range
    # model XY -> sheet feet, for hatching in paper units
    a, b_, c, d = v.scale * bx[0], v.scale * by[0], v.scale * bx[1], v.scale * by[1]
    ox = v.offset[0] - v.scale * (o[0] * bx[0] + o[1] * bx[1])
    oy = v.offset[1] - v.scale * (o[0] * by[0] + o[1] * by[1])
    to_paper = [a, c, b_, d, ox, oy]
    crop_paper = affine_transform(sbox(*v.crop), [v.scale, 0, 0, v.scale, v.offset[0], v.offset[1]])
    pattern_width = (pens.model_width_pt(state.PEN_PATH, 1, v.scale) if state.PEN_PATH else None) or HATCH_PT
    ops_first, names_first = [], []  # the strokes that go under the others (_faint)
    n, ops, names = 0, [], []  # names: each stroke's layer (layers.stroke)
    view_hides = state.HIDDEN.get(v.view_id, frozenset()), state.HIDDEN_FILTERS.get(v.view_id, ())
    clear = {c: t for c, t in v.transparencies.items() if c not in linkgeom.SHOWS_THROUGH or c == -2000038} if v.reflected else {}
    hiders = sheer = None  # what hides the building's elements in a ceiling plan, in every model: gathered
    # where a model's lines are worked out (a reprint reads them all back)

    def hide():
        nonlocal hiders, sheer
        if hiders is None:
            hiders = [t for it in link_items for t in
                      (linkgeom.ceiling_plan_hiders(in_view(in_crop(it[0], v), v), cut, max(depth, _top), *view_hides,
                                                    symbols=it[2], right=tuple(bx), detail=v.detail_level, see_through=frozenset(clear)) if v.reflected
                       else linkgeom.cut_areas(in_view(in_crop(it[0], v), v), cut, *view_hides))]
            sheer = [s for it in link_items for s in linkgeom.sheer_surfaces(in_view(in_crop(it[0], v), v), cut, max(depth, _top), clear, *view_hides)] if clear else []
        return {"hiders": hiders, "sheer": sheer, "see_through": frozenset(clear)} if v.reflected else {"cut_over": hiders}
    link_items = [it for it in link_items if getattr(it[2], "link", None) not in v.hidden_links]
    others = [_placed(it[2]) for it in link_items] + [sorted(clear.items())]
    for k, (items, cut_patterns, symbols, stair_edges) in enumerate(link_items):
        pale = Pale(v, symbols)
        # the walk limited to the crop (on the model's own list, whose boxes are worked out once);
        # a ceiling plan's occluders the whole model's (plan_lines' occluder_items)
        all_items = in_view(items, v) if v.reflected else None
        items = in_view(in_crop(items, v), v)
        top = max(depth, _top) if v.reflected else None  # a ceiling plan looks up to its view depth
        hidden, filters = view_hides
        compute = lambda: linkgeom.plan_lines(items, min(bottom, depth), cut, hidden, symbols, top, stair_edges, filters, view_top=_top,  # noqa: E731, B023
                                              record=True, right=tuple(bx), detail=v.detail_level,
                                              occluder_items=all_items, **hide())
        # where none of the model's elements reach the crop, its stairs' lines at most: no file
        # (worked out again at no cost; most models in most views of a job of many links)
        res = viewlines.kept(_view_key(k, symbols, v, min(bottom, depth), cut, hidden, top, filters, _top, tuple(bx), others), compute,
                             keep_empty=bool(items))
        cuts, proj, regions, coloured = res[0], res[1], res[2], res[3]
        dashed = res[4] if len(res) > 4 else []
        source = getattr(getattr(symbols, "saved", None), "path", None)
        look = _print_look(k, v.scale)
        proj, behind = _faint(proj) if clear else (proj, None)
        lines = [(s, w, c, d, "") for s, w, c, d in _by_pen(proj, pens.PROJECTION, v.scale, LINK_PROJ_PT, source, BLACK, pale)]
        lines += [(s, w, c, d, " cut") for s, w, c, d in _by_pen(cuts, pens.CUT, v.scale, LINK_CUT_PT, source, BLACK, pale)]
        if dashed:
            lines.append((dashed, LINK_PROJ_PT, pale.building, "3 2", " hidden"))
        for rgb, segs in coloured.items():  # in the system's colour, at its category's pen
            for s, w, _c, _d in _by_pen(segs, pens.PROJECTION, v.scale, LINK_SYSTEM_PT):
                owner = s.table[s.codes[0]] if hasattr(s, "codes") else None
                faint = owner[2] in pale if owner else pale.all
                lines.append((s, w, halftone(rgb) if faint else rgb, None, ""))
        under = [(s, w, c, d, "") for s, w, c, d in _by_pen(behind, pens.PROJECTION, v.scale, LINK_PROJ_PT, source, BLACK, pale)] if behind else []
        lines += under
        first = {id(line[0]) for line in under}  # painted before every model's other lines
        changed = _changed(items, state.FILTER_LOOKS.get(v.view_id, ()))
        fills = {}
        if in_colours(v) and getattr(symbols, "link", None) is None:
            ducts, areas, marks = _ducts(v, footprints, min(bottom, depth), _top)
            lines, fills = _relooked(lines + ducts, changed, items, False, _painter(surfaces.paint(source, symbols), items, areas, v, cut, _top, pale), areas, cut, marks)
        elif changed:
            lines, fills = _relooked(lines, changed, items, v.reflected)
        for (segs, width, colour, dashes, suffix), keep, vx, vy in _clipped(lines, v.crop, (o, bx, by)):
            for area, rgb, pattern in fills.get(id(segs), ()):
                area = affine_transform(area, to_paper).intersection(crop_paper)
                if rgb is not None and state.RECORD is not None:
                    _record_fill(area, segs.table[segs.codes[0]], rgb)
                elif rgb is not None and (text := _fill_ops(affine_transform(area, [PT, 0, 0, PT, 0, 0]), rgb)):
                    ops.append(text)
                    names.append(layers.category(segs.table[segs.codes[0]][2]) if state.LAYERS else None)
                if pattern is not None:
                    _add_hatch(ops, names, *_hatch_lines(area, pattern[1], (ox, oy)), *look(pattern[0], pattern_width))
            n += int(keep.sum())
            colour, width = look(colour, width)
            if state.RECORD is not None:
                record_segments(segs.owners, keep, (v.offset[0] + v.scale * vx) * 12, (v.offset[1] + v.scale * vy) * 12,
                                suffix, colour, width)
                continue
            _add(*((ops_first, names_first) if id(segs) in first else (ops, names)), segs, keep, (v.offset[0] + v.scale * vx) * PT, (v.offset[1] + v.scale * vy) * PT, colour, width,
                 dashes)
        hx, hy = [], []
        for mats, area in regions:
            grids = cut_patterns.get(mats)
            if not grids:
                for lay in mats.split("|"):
                    lay_s = lay.strip()
                    if lay_s in cut_patterns:
                        grids = cut_patterns[lay_s]
                        break
            if not grids:
                continue
            region = affine_transform(area, to_paper).intersection(crop_paper)
            xs, ys = _hatch_lines(region, grids, (ox, oy))
            hx += xs
            hy += ys
        _add_hatch(ops, names, hx, hy, *look(pale.building, HATCH_PT))
    layers.stroke(page, ops_first + ops, names_first + names)
    return n


def _faint(segs):
    """`segs` (an _Owned list, or Lines) as two Lines: those of full strength, and those behind a
    see-through surface (linkgeom.Faint), which are painted first: over a darker line in the same
    place (a slab's edge along a wall's) they would pale it."""
    from ..geometry import linkgeom
    c = viewlines.coded(segs)
    faint = np.array([isinstance(s, linkgeom.Faint) for s in c.style_table], bool)[c.style_codes] if len(c) else np.zeros(0, bool)
    return tuple(viewlines.Lines(c.arr[k], c.owner_codes[k], c.owner_table, c.style_codes[k], c.style_table) for k in (~faint, faint))


def _hatch_lines(region, grids, anchor):
    """([(x0, x1)], [(y0, y1)]) of a pattern's strokes in `region` (sheet feet); a dot is a 0.1 pt one."""
    from ..elements import patterns
    dashes, dots = patterns.hatch(region, grids, anchor)
    return ([(p[0], q[0]) for p, q in dashes] + [(p[0], p[0] + 0.1 / PT) for p in dots],
            [(p[1], q[1]) for p, q in dashes] + [(p[1], p[1]) for p in dots])


def _add_hatch(ops, names, hx, hy, colour, width):
    """The strokes of a hatching (_hatch_lines) after those of `ops`, or to the recorded drawing."""
    if hx and state.RECORD is not None:
        from ..formats.drawing import Prim
        state.RECORD.append(Prim([[(a * 12, c * 12), (b * 12, d * 12)] for (a, b), (c, d) in zip(hx, hy)], "hatch", "", colour, width))
    elif hx:
        ops.append((np.array(hx) * PT, np.array(hy) * PT, colour, width, 1, None))
        names.append(layers.HATCHING)


def _changed(items, looks):
    """{element id: filters.Look} of the elements the view's filters draw otherwise."""
    if not looks:
        return {}
    from ..geometry import linkgeom
    from ..model import filters
    known, out = {}, {}
    for it in items:
        category = it.category or linkgeom.IFC_CATEGORY.get(it.cls, 0)
        key = (category, it.classification, id(it.values))
        if key not in known:
            known[key] = filters.look(looks, category, it.classification, it.values)
        if known[key] is not None:
            out[it.tag] = known[key]
    return out


def _painter(paint, items, footprints, v, cut, top, pale):
    """The fill of an element in a plan of solid colours, for _relooked: element id -> [(area in
    model XY, rgb or None, pattern or None)], by surfaces.Paint; `footprints` {element id: (area, top)} (_ducts')."""
    from ..geometry import linkgeom
    by_id = {it.tag: it for it in items}

    def of(tag, category, clear=None):
        if tag in footprints:
            got = [(footprints[tag][0], *paint.surface(None, tag, category, clear))]
        elif tag in by_id:
            it = by_id[tag]
            got = paint.of(it, v, cut, top if it.category in linkgeom.ABOVE_CUT else None, clear)
        else:
            got = []
        if category not in pale:
            return got
        # the services' background prints its patterns but no fill (that model's electrical and mechanical plans)
        return [(area, None if pale.background else rgb and halftone(rgb), pattern and (halftone(pattern[0]), pattern[1]))
                for area, rgb, pattern in got]
    return of


def _relooked(lines, changed, items, up, paint=None, footprints=(), cut=None, marks=()):
    """(lines, {id of a layer's segments: [(area, rgb, pattern)]}): draw_links' layers with the elements
    `changed` (_changed) in their filters' colours, and the solid fills (model XY) that go under
    an element's first layer: its filter's, else what `paint` (_painter) gives it. The layers are put in the order of the elements' tops (bottoms,
    looking `up`), so that a fill hides what lies under its element and not what lies over it, as
    in Revit's prints of an MEP model's cable trays. What a plan's `cut` goes through is seen from
    there down, not from its top: a shaft's box does not hide the ducts that come up in it (that
    model's roof plans). `marks` (_ducts') are put over their duct and the bend it is joined to,
    unless something stands between them there, and under the rest."""
    from ..geometry import linkgeom, surfaces
    heights = {it.tag: -it.verts[:, 2].min() if up else it.verts[:, 2].max() for it in items if len(it.verts)}
    heights.update({tag: top for tag, (_area, top) in dict(footprints).items()})
    tops = dict(heights)
    if cut is not None:
        for it in items:  # a light hung over the cut keeps its own height; a zone's box the cut goes through does not
            if it.tag in tops and it.category not in linkgeom.MEP_ABOVE_CUT and not (
                    it.category in linkgeom.ABOVE_CUT and it.verts[:, 2].min() >= cut):
                tops[it.tag] = min(tops[it.tag], cut)
    split = []
    for tag, joined, layer, _fill in marks:
        own = tops.get(tag, -math.inf), heights.get(tag, -math.inf), tag
        over = max([own] + [(tops[t], heights[t], t) for t in joined if t in tops])
        if _between(own[0], over[0], np.asarray(layer[0]).mean(axis=(0, 1)), tops, items, {tag, *joined}):
            over = own
        split.append((*over, 1, layer))
    for segs, width, colour, dashes, suffix in lines:
        if not len(segs):
            continue
        if not hasattr(segs, "codes"):
            c = viewlines.coded(segs)
            segs = _Segs(c.arr, c.owner_codes, c.owner_table)
        codes = np.asarray(segs.codes)
        arr, idx = np.asarray(segs.arr), np.argsort(codes, kind="stable")
        for take in np.split(idx, np.nonzero(np.diff(codes[idx]))[0] + 1):
            owner = segs.table[codes[take[0]]]
            tag = owner[0] if owner else None
            look = changed.get(tag)
            if look is not None:
                colour_ = (look.line if look.line and not suffix else None) or colour
                colour_ = halftone(colour_) if look.halftone else colour_
            else:
                colour_ = colour
            split.append((tops.get(tag, -math.inf), heights.get(tag, -math.inf), tag or 0, 0, (_Segs(arr[take], codes[take], segs.table), width, colour_, dashes, suffix)))
    split.sort(key=lambda s: s[:4])  # an element's layers together, in the order they had
    fills: dict = {id(layer[0]): fill for _tag, _joined, layer, fill in marks if fill}
    own: dict = {}
    for _z, _top, tag, mark, layer in split:
        if mark:
            continue
        if tag in changed and changed[tag].fill or paint is not None and tag:
            own.setdefault(tag, []).append(layer[0])
    for tag, layers_ in own.items():
        if tag not in changed or not changed[tag].fill:
            segs = layers_[0]
            owner = segs.table[segs.codes[0]]
            look = changed.get(tag)
            got = paint(tag, owner[2] if owner else 0, look.clear if look else None)
            if look and look.halftone:
                got = [(area, rgb and halftone(rgb), pattern and (halftone(pattern[0]), pattern[1])) for area, rgb, pattern in got]
            if got:
                fills[id(segs)] = got
            continue
        area = _enclosed(np.concatenate([segs.arr for segs in layers_]))
        look = changed[tag]
        rgb = surfaces.on_paper(look.fill, look.clear or 0.0)
        if not area.is_empty and rgb is not None:
            fills[id(layers_[0])] = [(area, halftone(rgb) if look.halftone else rgb, None)]
    return [s[-1] for s in split], fills


def _between(low, high, at, tops, items, but):
    """Whether an item other than `but` has its top between the two heights over the point `at`."""
    return any(low + 1e-6 < tops.get(it.tag, low) < high and it.tag not in but
               and (it.verts[:, :2].min(axis=0) <= at).all() and (at <= it.verts[:, :2].max(axis=0)).all() for it in items if len(it.verts))


def _enclosed(segs):
    """The area an element's plan lines enclose, their inner lines (a ladder's rungs) included.
    Not its mesh's shadow: a fitting drawn from its saved graphics may have only a box for one."""
    import shapely
    ends = np.round(np.asarray(segs, float), 4)  # to 0.0001 ft: lines meant to meet do
    ends = ends[(ends[:, 0] != ends[:, 1]).any(axis=1)]
    if not len(ends):
        return shapely.Polygon()
    noded = shapely.union_all(shapely.linestrings(ends), grid_size=1e-4)
    return shapely.union_all(shapely.get_parts(shapely.polygonize(shapely.get_parts(noded))))


def _rings(area):
    """The rings of an area's polygons: none where it lies outside the crop or only touches it."""
    return [list(ring.coords) for part in getattr(area, "geoms", [area]) if part.geom_type == "Polygon" and not part.is_empty
            for ring in (part.exterior, *part.interiors)]


def _fill_ops(area, rgb):
    """The operators that fill `area` (sheet points, y up), its holes left out."""
    out = [f"q {rgb[0]:.4g} {rgb[1]:.4g} {rgb[2]:.4g} rg\n"]
    for ring in _rings(area):
        pts = [f"{x:.2f} {y:.2f}" for x, y in ring[:-1]]
        out.append(f"{pts[0]} m\n" + "".join(f"{p} l\n" for p in pts[1:]) + "h\n")
    return "".join(out) + "f* Q\n" if len(out) > 1 else ""


LINK_BLUE = (0.0, 0.0, 1.0)


def _print_look(k, scale):
    """(colour, width) -> (colour, width) of the `k`th source's lines (0 the host, then the links)
    as the print's options draw them: View links in blue (state.LINKS_BLUE) a link's in blue;
    Replace halftone with thin lines (state.HALFTONE_THIN) what is black in halftone in black at
    the model's thinnest pen (pen 1) at the view's scale, not grey."""
    blue = state.LINKS_BLUE and k > 0
    if not (state.HALFTONE_THIN or blue):
        return lambda colour, width: (colour, width)
    thin_pt = (pens.model_width_pt(state.PEN_PATH, 1, scale) if state.PEN_PATH else None) or 0.18

    def look(colour, width):
        if state.HALFTONE_THIN and colour == HALFTONE:
            colour, width = BLACK, min(width, thin_pt)
        return (LINK_BLUE if blue else colour), width
    return look


def _clipped(layers, crop, view=None):
    """[(layer, keep, x, y)]: each layer's segments (layer[0], (N, 2, 2)) clipped to the crop,
    as _clip_to_rect, in one clip for all (a plan's thousands of strokes, an element and pen
    each, of a few dozen segments); `view` (origin, x axis, y axis) takes model XY to the view's
    first."""
    live = [(layer, getattr(layer[0], "arr", None)) for layer in layers if len(layer[0])]
    live = [(layer, np.asarray(layer[0], dtype=np.float64) if a is None else a) for layer, a in live]
    if not live:
        return []
    arr = np.concatenate([a for _layer, a in live])
    if view is None:
        x, y = arr[:, :, 0], arr[:, :, 1]
    else:
        o, bx, by = view
        x = (arr[:, :, 0] - o[0]) * bx[0] + (arr[:, :, 1] - o[1]) * bx[1]
        y = (arr[:, :, 0] - o[0]) * by[0] + (arr[:, :, 1] - o[1]) * by[1]
    keep, x, y = _clip_to_rect(x, y, crop)
    at = np.cumsum([len(a) for _layer, a in live])[:-1]
    return list(zip([layer for layer, _a in live], np.split(keep, at), np.split(x, at), np.split(y, at)))


_SECTION_LINES = {}  # {draw_section key: sections.lines result}: the last few sections drawn


def _rounded(x, places=6):
    """Nested tuples of floats rounded (a key: copies of a view differ in the last digits)."""
    if isinstance(x, (tuple, list)):
        return tuple(_rounded(y, places) for y in x)
    return round(x, places) if isinstance(x, float) else x


def _section_key(v, link_items, hidden):
    """What a section's or elevation's linework depends on, beside the code (viewlines.folder): the
    models, in order, by file (viewlines.stamp) and placement (the sheet batches list a different
    set each), and the view's frame, depth, crop, detail level, phase and what it hides."""
    models = []
    for it in link_items:
        place = getattr(it[2], "place", None)
        models.append((viewlines.stamp(getattr(getattr(it[2], "saved", None), "path", None)), None if place is None else place.tobytes().hex()))
    return ("section", models, _rounded((v.view_origin, v.view_basis, v.depth, v.crop)), sorted(hidden),
            v.detail_level, repr(v.phase), _options_key(v))


def draw_section(page, v, link_items):
    """A section or elevation viewport's model linework (sections.py): cut at the view plane in
    cut pens, projected beyond it with hidden lines removed, each line in its category's pen,
    clipped to the crop."""
    from ..geometry import sections
    if not (link_items and sections.is_section(v)) or not v.scale:
        return 0  # no scale: a perspective 3D view looking level (Golden Nugget's "3D Fassade_Genehmigung"), not a section
    hidden = state.HIDDEN.get(v.view_id, frozenset())
    # views of one frame, depth, crop and phase (Golden Nugget's V1 / V2 / V3 - Schnitt, design
    # option variants on one sheet) draw the same lines: worked out once
    key = (id(link_items), _rounded((v.view_origin, v.view_basis, v.depth, v.crop)), hidden, v.detail_level, repr(v.phase), _options_key(v))
    hit = _SECTION_LINES.get(key)
    if hit is None:
        items = [(in_view(it[0], v),) + tuple(it[1:]) for it in link_items]
        hit = viewlines.kept(_section_key(v, link_items, hidden), lambda: sections.lines(v, items, hidden, v.detail_level))
        if len(_SECTION_LINES) >= 4:  # a sheet's few: its viewports interleave them (V3, V1, V2)
            del _SECTION_LINES[next(iter(_SECTION_LINES))]
        _SECTION_LINES[key] = hit
    cuts, proj = hit
    pale = Pale(v, link_items[0][2])
    source = getattr(getattr(link_items[0][2], "saved", None), "path", None)  # the host's (sections draw the first source)
    lines = [(s, w, c, d, "") for s, w, c, d in _by_pen(proj, pens.PROJECTION, v.scale, LINK_PROJ_PT, source, BLACK, pale)]
    lines += [(s, w, c, d, " cut") for s, w, c, d in _by_pen(cuts, pens.CUT, v.scale, LINK_CUT_PT, source, BLACK, pale)]
    return _draw_lines(page, v, lines)


def draw_legend(page, v, components):
    """A legend's components (geometry.legends) of the viewport's view, each line in its graphics
    style's pen, or its type's category's. What the view hides, by category or one by one, is left out."""
    from ..geometry import linkgeom
    mine = components.get(v.view_id)
    if not (mine and v.view_basis and v.view_origin and v.crop and v.scale):
        return 0
    hidden = state.HIDDEN.get(v.view_id, frozenset())
    categories = pens.style_categories(state.PEN_PATH) if state.PEN_PATH and hidden else {}
    right, up, origin = (np.asarray(a, dtype=float)[:2] for a in (v.view_basis[0], v.view_basis[1], v.view_origin))
    segs = linkgeom._Owned()
    for c in mine:
        if c.category in hidden or c.element_id in v.hidden_elements:
            continue
        linkgeom._Owned.owner = (c.element_id, "", c.category)
        for piece, style in zip((c.segments - origin) @ np.stack([right, up], axis=1), c.styles):
            if categories.get(style, (None,))[0] in hidden:
                continue  # a subcategory the view hides
            linkgeom._Owned.style = style
            segs.extend([(piece[0], piece[1])])
    linkgeom._Owned.style = None
    return _draw_lines(page, v, [(s, w, c, d, "") for s, w, c, d in
                                 _by_pen(segs, pens.PROJECTION, v.scale, LINK_PROJ_PT, state.PEN_PATH, (0.0, 0.0, 0.0), v.halftones)])


def _draw_lines(page, v, lines):
    """Strokes `lines` [(segments, width, colour, dashes, export layer suffix)], view feet, clipped
    to the viewport's crop, or records them for an export."""
    n, ops, names = 0, [], []
    for (segs, width, colour, dashes, suffix), keep, vx, vy in _clipped(lines, v.crop):  # view feet
        n += int(keep.sum())
        if state.RECORD is not None:
            record_segments(segs.owners, keep, (v.offset[0] + v.scale * vx) * 12, (v.offset[1] + v.scale * vy) * 12,
                            suffix, colour, width)
            continue
        _add(ops, names, segs, keep, (v.offset[0] + v.scale * vx) * PT, (v.offset[1] + v.scale * vy) * PT, colour, width, dashes)
    layers.stroke(page, ops, names)
    return n


def _add(ops, names, segs, keep, x, y, colour, width, dashes):
    """The kept segments (x, y: sheet points) as a stroke of `ops`, and its layer in `names`: with
    state.LAYERS, a stroke per category of the segments' owners (layers.category)."""
    if not state.LAYERS:
        ops.append((x[keep], y[keep], colour, width, 1, dashes))
        names.append(None)
        return
    if hasattr(segs, "codes"):
        codes, table = segs.codes, segs.table
    else:
        coded = viewlines.coded(segs)
        codes, table = coded.owner_codes, coded.owner_table
    cats = np.asarray([(o[2] if o else 0) or 0 for o in table] or [0], np.int64)[codes][keep]
    xs, ys = x[keep], y[keep]
    for cat in dict.fromkeys(cats.tolist()):
        at = cats == cat
        ops.append((xs[at], ys[at], colour, width, 1, dashes))
        names.append(layers.category(cat))


def _by_pen(segs, kind, scale, fallback, source=None, colour=None, halftones=frozenset()):
    """[(segments, width pt, colour, dashes)]: `segs` (an _Owned list) split by pen, colour and
    line pattern (dash lengths in points, None solid). A segment
    drawn in a family's graphics style (`.styles`, a GStyleElem of `source`, the file its saved
    graphics come from) takes that style's pen (projection lines) and colour; otherwise its
    element's category's pen from the model's Object Styles, cut or projection, at the view's
    scale (links By Host View take the host's), `fallback` where none. `colour` is where
    neither gives one. `halftones`: the categories the view draws so (Pale)."""
    from ..geometry import linkgeom
    if not len(segs) or state.PEN_PATH is None:
        return [(segs, fallback, colour, None)]
    by_style = source is not None and colour == (0.0, 0.0, 0.0)
    style_pens = pens.style_pens(source) if by_style else {}
    style_rgb = pens.style_colours(source) if by_style else {}
    cat_rgb = pens.category_colours(state.PEN_PATH) if by_style else {}
    style_dash = pens.style_dashes(source) if source is not None else {}
    cat_dash = pens.category_dashes(state.PEN_PATH)
    lines = viewlines.coded(segs)
    # the work is per distinct (owner, style) pair, a few thousand of a plan's million segments
    ns = max(len(lines.style_table), 1)
    pairs, first, inv = np.unique(lines.owner_codes * ns + lines.style_codes, return_index=True, return_inverse=True)
    groups, look = {}, {}
    pair_gid = np.empty(len(pairs), np.int64)
    for p in np.argsort(first, kind="stable").tolist():  # pairs, so groups, in the order first met
        oc, sc = divmod(int(pairs[p]), ns)
        owner, style = lines.owner_table[oc], lines.style_table[sc]
        cat = owner[2] if owner else 0
        key = (cat, style)
        style, strength = style if isinstance(style, linkgeom.Faint) else (style, 1.0)
        hit = look.get(key)
        if hit is None:
            w = None
            if style is not None and kind == pens.PROJECTION and style in style_pens:
                w = pens.model_width_pt(state.PEN_PATH, style_pens[style], scale)
            w = w or pens.category_width_pt(state.PEN_PATH, cat, kind, scale) or fallback
            rgb = style_rgb.get(style) if style is not None else None
            if rgb is None and by_style:  # its category's line colour (Object Styles)
                rgb = cat_rgb.get(cat, {}).get(kind)
            dash = style_dash.get(style) if style is not None else None
            if dash is None and (style is None or style not in style_dash):
                dash = cat_dash.get(cat, {}).get(kind)
            rgb = rgb or colour
            if rgb and by_style and cat in halftones:
                rgb = halftone(rgb)
            if rgb and strength < 1:
                rgb = tuple(1 - (1 - c) * strength for c in rgb)
            hit = look[key] = (w, rgb, dash)
        gkey = ((owner[0] if owner and owner[0] is not None else -1),) + hit
        g = groups.get(gkey)
        if g is None:
            g = groups[gkey] = len(groups)
        pair_gid[p] = g
    # element by element, in id order, as Revit's PDF draws them (test02: the window's frame lines,
    # then its trim's over them); an element's pens in the order first met, its segments in theirs
    keys = list(groups)
    order = sorted(range(len(keys)), key=lambda g: keys[g][0])
    rank = np.empty(len(keys), np.int64)
    rank[order] = np.arange(len(keys))
    seg_rank = rank[pair_gid[inv.ravel()]]
    idx = np.argsort(seg_rank, kind="stable")
    # one stroke per element and pen, as before: merging an element's lines with the next's in
    # the same pen drew the same lines but less ink where thin grey lines overlap (one path's
    # coverage is not summed), M106's recall 94.5 -> 93.7
    bounds = np.searchsorted(seg_rank[idx], np.arange(len(keys) + 1)).tolist()
    out = []
    for r, g in enumerate(order):
        _e, w, c, d = keys[g]
        take = idx[bounds[r]:bounds[r + 1]]
        out.append((_Segs(lines.arr[take], lines.owner_codes[take], lines.owner_table), w, c, d))
    return out


class _Segs:
    """(N, 2, 2) segments with each one's owner (`.owners`, as _Owned's), kept as codes into a
    table (viewlines.Lines) and listed only when asked for (export)."""
    __slots__ = ("arr", "codes", "table")

    def __init__(self, arr, codes, table):
        self.arr, self.codes, self.table = arr, codes, table

    def __len__(self):
        return len(self.arr)

    def __array__(self, dtype=None, copy=None):
        return self.arr if dtype is None else self.arr.astype(dtype, copy=False)

    @property
    def owners(self):
        return [self.table[c] for c in self.codes.tolist()]


def _record_fill(area, owner, rgb):
    """An element's fill (sheet feet) as a Prim of the recorded drawing, as record_segments' lines."""
    from ..core import categories
    from ..formats.drawing import Prim
    rings = [[(x * 12, y * 12) for x, y in ring] for ring in _rings(area)]
    if rings:
        eid, _family, cat = owner
        state.RECORD.append(Prim(rings, categories.name(cat), f"E{eid}", None, 0.0, True, rgb))


def record_segments(owners, keep, x, y, suffix, colour, width):
    """The kept segments ((N, 2) sheet-inch x, y) as one Prim per owning element, on its category's
    layer (+ suffix: " cut", " hidden"), grouped as "E<element id>"."""
    from ..core import categories
    from ..formats.drawing import Prim
    by = {}
    for i in np.nonzero(keep)[0].tolist():
        by.setdefault(owners[i], []).append(i)
    for owner, idx in by.items():
        eid, family, cat = owner if owner else (None, "", 0)
        group = f"E{eid}" if eid is not None else ""
        if group and group not in state.RECORD_META:
            state.RECORD_META[group] = {"element": eid, "family": family, "category": categories.name(cat)}
        state.RECORD.append(Prim([[(x[i, 0], y[i, 0]), (x[i, 1], y[i, 1])] for i in idx], categories.name(cat) + suffix, group,
                           colour, width))
