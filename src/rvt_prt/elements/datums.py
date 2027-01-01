"""View references and datums drawn in views: elevation markers and section lines in plans,
level lines in sections and elevations. They have no saved graphics (their channel-103 records
are dummies); Revit draws them from their records and their types.

Decoded (oracle/test02, against Revit's DXF and PDF), from element records' object graphs:
- InteriorElev (an elevation marker): `m_pos` (model feet), `m_symbolId` the view type
  (DBViewType `m_elevatnAttrId` -> InteriorElevAttributes: `m_width` the marker's diameter on
  paper (feet), `m_shape` 1 circle, `m_elevationSymbolId` its family, -1 for Revit's own),
  `m_arrowIds`. Each InteriorElevArrow is the elevation's Viewer: its `m_boundedSpace` basis's
  third row is the direction the elevation looks. Revit draws, without a family, the circle
  (radius m_width / 2, centred on m_pos) and per arrow a line from the circle outward along the
  looking direction, m_width / 2 long, all at paper size.
- Section (a section's Viewer): `m_frontCut` [[x, y, z] x 2], the section line drawn in plans;
  its type's SectionAttributes `m_sectionHeadFamilyTagId` / `m_sectionTailFamilyTagId` -1: no
  heads (not drawn here yet when a type has them).
- Level: its datum plane's `Plane.m_Envelope` corners (plane coordinates along m_xVec / m_yVec
  from m_origin, at the level's height): in a section or elevation the level line spans the
  envelope seen along the view's right axis (test02's elevations: 0..30 ft, -15..15 ft as Revit;
  its section's line ends 5.5 ft short at one end, a per-view extent not found). The level type's
  `m_familyTagId` -1: no head.
All print at annotation pen 1 in test02 (0.85 pt); their categories' pens are not decoded.

A section's view (Section.m_dbViewId, a DBViewSection) holds its project and shared
parameters (views._sheet_params), which view filters on sections test: a 156 MB MEP model's plans
each hide the sections whose "system" parameter (a project parameter) is not their own system's,
leaving a lighting plan none of its 54 section lines, as Revit's print of it does.

Each arrow and each Section names its view (`m_dbViewId`, a DBViewSection in TestProject2 and
Snowdon HVAC): the view a printed sheet's link from the mark goes to (plan_marks).

Which plans show a marker: those whose view range reaches its Viewer's vertical extent
(m_boundedSpace: origin z and the up axis's bounds) at all: of an MEP model's 41 floor plans printed,
Revit shows its two markers on the 20 of the three storeys they reach into, and hides them where the
view hides them one by one. A section: those whose cut plane lies within it. Both at a scale no coarser than its
`m_coarserScale` (Revit's "Hide at scales coarser than": 0.01 is 1:100).
"""
import functools

import numpy as np

from ..model.pens import _records


@functools.cache
def read(path):
    """(markers [(position, radius ft on paper, [(looking direction, extent, view id, element id)],
    element id)], section lines [((p0, p1), extent, {parameter id: value} of the section's view,
    view id, element id)], levels [(height, [4 envelope corners xy], element id)]); an extent is (z low, z high, coarsest scale shown), a
    view id the elevation's or section's view (m_dbViewId; None if it has none)."""
    from ..core import diskcache
    return diskcache.cached(path, "datums", ("datums", "pens", "views", "objgraph", "registry"), lambda: _read(path))


def _id(f, key):
    return f[key]["m_id"]["m_id64"]


def _extent(f):
    """(z low, z high, coarsest scale shown) of a Viewer record's fields."""
    bs = f["m_boundedSpace"]
    z0 = bs["m_orig"][2]
    up = np.asarray(bs["m_basis"][1], float)
    (hi, lo) = bs["m_boundOffset"][1]
    zs = [z0 + up[2] * hi, z0 + up[2] * lo]
    return min(zs), max(zs), f.get("m_coarserScale", 0.0)


def _read(path):
    recs = {}
    from ..model import views
    for name in ("InteriorElev", "InteriorElevArrow", "Section", "Level", "DBViewType", "InteriorElevAttributes", "DBViewSection"):
        recs[name] = {eid: g.objects for eid, g in _records(path, name)}
    looks = {eid: (objs[0].fields["m_boundedSpace"]["m_basis"][2], _extent(objs[0].fields), _view(objs[0].fields), eid)
             for eid, objs in recs["InteriorElevArrow"].items()}
    markers = []
    for eid, objs in recs["InteriorElev"].items():
        f = objs[0].fields
        width = 0.5 / 12  # Revit's default marker
        vt = recs["DBViewType"].get(_id(f, "m_symbolId"))
        if vt:
            attr = recs["InteriorElevAttributes"].get(_id(vt[0].fields, "m_elevatnAttrId"))
            if attr:
                width = attr[0].fields["m_width"]
        dirs = [looks[a["m_id"]["m_id64"]] for a in f.get("m_arrowIds", []) if a["m_id"]["m_id64"] in looks]
        markers.append((tuple(f["m_pos"]), width / 2, dirs, eid))
    params = lambda f: views._sheet_params(_Graph(recs["DBViewSection"].get(f.get("m_dbViewId", {}).get("m_id", {}).get("m_id64"), [])))
    sections = [(tuple(map(tuple, objs[0].fields["m_frontCut"])), _extent(objs[0].fields), params(objs[0].fields),
                 _view(objs[0].fields), eid)
                for eid, objs in recs["Section"].items() if objs[0].fields.get("m_frontCut")]
    levels = []
    for eid, objs in recs["Level"].items():
        plane = next((o.fields for o in objs if o.name == "Plane"), None)
        if plane is None:
            continue
        o, xv, yv = (np.asarray(plane[k], float) for k in ("m_origin", "m_xVec", "m_yVec"))
        (u0, v0), (u1, v1) = plane["m_Envelope"]["m_corners"]
        corners = [tuple((o + u * xv + v * yv)[:2]) for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1))]
        levels.append((float(o[2]), corners, eid))
    return markers, sections, levels


def _view(f):
    """The view a Viewer record's mark stands for (m_dbViewId), or None."""
    from ..core import objgraph
    return objgraph.ref(f.get("m_dbViewId"))


class _Graph:
    """The objects of a record, as views._sheet_params reads them."""
    def __init__(self, objects):
        self.objects = objects


def plan_marks(v, path, hides_section=lambda params: False, shows_view=lambda vid: True, families=None):
    """[(kind, data, view id)] in sheet feet for a plan viewport: ("circle", (centre, radius),
    None) and ("line", (p, q), view id) of elevation markers (a line per arrow, the elevation's
    view) and section lines (the section's) inside its crop; `hides_section` takes a section's view
    parameters and says whether the viewport's view hides it (its filters). `shows_view` says
    whether a mark of a view is drawn (Revit's Hide unreferenced view tags: those of views on no
    sheet not); a marker none of whose arrows is drawn is not either. A marker of `families`
    (families.elevation_marks) is its family's: ("arrow", (p, q, marker id, arrow id, its pointer's
    x and y axes on the sheet), view id) for each arrow, from its centre along its line."""
    if not (v.view_basis and v.view_origin):
        return []
    markers, sections, _levels = read(path)
    (bx, by, _bz), o = v.view_basis, v.view_origin
    x0, y0, x1, y1 = v.crop or (-1e4, -1e4, 1e4, 1e4)

    def view(p):
        return ((p[0] - o[0]) * bx[0] + (p[1] - o[1]) * bx[1], (p[0] - o[0]) * by[0] + (p[1] - o[1]) * by[1])

    def sheet(u, w):
        return (v.offset[0] + v.scale * u, v.offset[1] + v.scale * w)

    cut = v.view_range[2] if v.view_range else None

    def shown(extent):
        lo, hi, coarsest = extent
        return (cut is None or lo - 1e-6 <= cut <= hi + 1e-6) and v.scale >= coarsest - 1e-12

    def reached(extent):
        lo, hi, coarsest = extent
        if v.scale < coarsest - 1e-12:
            return False
        if cut is None:
            return True
        bottom, top = v.view_range[0], v.view_range[4]
        return (top is None or lo <= top + 1e-6) and (bottom is None or hi >= bottom - 1e-6)

    out = []
    for pos, r, dirs, eid in markers:
        if eid in v.hidden_elements:
            continue
        u, w = view(pos)
        dirs = [(d, vid, arrow) for d, extent, vid, arrow in dirs
                if reached(extent) and shows_view(vid) and arrow not in v.hidden_elements]
        if not dirs or not (x0 <= u <= x1 and y0 <= w <= y1):
            continue
        c = sheet(u, w)
        drawn = (families or {}).get(eid)
        if drawn is None:
            out.append(("circle", (c, r), None))
        for d, vid, arrow in dirs:
            du, dw = d[0] * bx[0] + d[1] * bx[1], d[0] * by[0] + d[1] * by[1]
            n = np.hypot(du, dw)
            if n < 1e-9:
                continue
            du, dw = du / n, dw / n
            if drawn is not None:
                if arrow in drawn[1]:
                    over, right = drawn[1][arrow][:2]
                    x = np.array([np.dot(right, bx), np.dot(right, by)]) * (-1 if over else 1)
                    out.append(("arrow", (c, (c[0] + 2 * r * du, c[1] + 2 * r * dw), eid, arrow, (tuple(x.tolist()), (float(du), float(dw)))), vid))
                continue
            out.append(("line", ((c[0] + r * du, c[1] + r * dw), (c[0] + 2 * r * du, c[1] + 2 * r * dw)), vid))
    for (p0, p1), extent, params, vid, eid in sections:
        if eid in v.hidden_elements or not shown(extent) or hides_section(params) or not shows_view(vid):
            continue
        (ua, wa), (ub, wb) = view(p0), view(p1)
        out.append(("line", (sheet(ua, wa), sheet(ub, wb)), vid))
    return out


def section_levels(v, path):
    """[(p, q)] sheet feet: the level lines of a section or elevation viewport."""
    _m, _s, levels = read(path)
    right, up, _look = (np.asarray(b, float) for b in v.view_basis)
    o = np.asarray(v.view_origin, float)
    out = []
    for z, corners, eid in levels:
        if eid in v.hidden_elements:
            continue
        w = (np.array([0.0, 0.0, z]) - o) @ up
        if v.crop and not (v.crop[1] <= w <= v.crop[3]):
            continue
        us = [(np.array([x, y, z]) - o) @ right for x, y in corners]
        a, b = min(us), max(us)
        if b - a < 1e-6:
            continue
        out.append(((v.offset[0] + v.scale * a, v.offset[1] + v.scale * w), (v.offset[0] + v.scale * b, v.offset[1] + v.scale * w)))
    return out
