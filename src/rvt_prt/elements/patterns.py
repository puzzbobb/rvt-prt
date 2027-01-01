"""Fill patterns (FillPatternElem) and hatching with them, from the records' object graphs.

FillPatternElem.m_pFillPattern -> FillPattern: m_name and m_gridsArr -> FillGrid: m_angle (rad),
m_origin (u, v), m_deltas (shift, offset) and m_segs (dash, gap, dash, ... feet; a 0 dash is a
dot). Revit's Concrete (Snowdon 21874) is AutoCAD's AR-CONC / 300: grid 1 is 50°, origin 0,0,
shift 0.01377 (4.1298 / 300), offset -0.01966, dashes 0.0025 / 0.0275.
A material's cut pattern: MaterialElem.m_pMaterial -> Material m_name, m_cutPatternId.

A grid's lines pass through origin + k (shift·d + offset·n) for every integer k, d the direction
and n its left normal; along each line the dash list repeats from that point.
"""
import functools
import math
from dataclasses import dataclass


@dataclass
class Grid:
    angle: float
    origin: tuple
    shift: float
    offset: float
    segments: tuple


@functools.cache
def solid_ids(path):
    """The ids of the file's solid fills, its FillPatternElems without a line: 20 in Autodesk's
    Snowdon models, 68 in an MEP model whose 1,125 solid region types name it."""
    from ..core import objgraph
    return {eid for eid, g in objgraph.elements(path, ("FillPatternElem",))
            if any(o.name == "FillPattern" and not o.fields.get("m_gridsArr") for o in g.objects)}


@functools.cache
def by_id(rf, path):
    """{FillPatternElem id: (name, [Grid])}."""
    from ..core import objgraph
    out = {}
    for eid, g in objgraph.elements(path, ("FillPatternElem",)):
        fp = next((o.fields for o in g.objects if o.name == "FillPattern"), None)
        grids = [Grid(o.fields["m_angle"], tuple(o.fields["m_origin"]), o.fields["m_deltas"][0], o.fields["m_deltas"][1],
                      tuple(o.fields.get("m_segs", ()))) for o in g.objects if o.name == "FillGrid"]
        if fp and grids:
            out[eid] = (fp.get("m_name", ""), grids)
    return out


@functools.cache
def read(rf, path):
    """{pattern name: [Grid]}."""
    return {name: grids for name, grids in by_id(rf, path).values()}


@functools.cache
def material_cut_patterns(rf, path):
    """{material name: cut FillPatternElem id} (Snowdon's "Concrete, Cast-in-Place gray": 21874,
    Concrete)."""
    from ..core import objgraph
    known = by_id(rf, path)
    out = {}
    for _eid, g in objgraph.elements(path, ("MaterialElem",)):
        m = next((o.fields for o in g.objects if o.name == "Material"), None)
        pid = objgraph.ref(m.get("m_cutPatternId")) if m else None
        if pid in known:
            out.setdefault(m.get("m_name", ""), pid)
    return out


def _edges(poly):
    """((E, 2), (E, 2)): the start and end of every ring edge of the polygons in `poly` (lines
    or points beside them, as a clip can leave, are not hatched)."""
    import shapely
    polys = [p for p in shapely.get_parts(poly) if p.geom_type == "Polygon" and not p.is_empty]
    if not polys:
        return None, None
    xy, ring = shapely.get_coordinates(shapely.get_rings(polys), return_index=True)
    same = ring[1:] == ring[:-1]
    return xy[:-1][same], xy[1:][same]


def _spans(poly, grids, anchor, scale):
    """Per grid, its lines' runs inside the polygon: (grid, line numbers k, direction d, normal n,
    offset, shift, origin, rows into k, run starts, run ends), the runs along each line from its
    base point. A scanline clip: each line crosses the edges whose ends lie on either side of
    it (one end on the line counts as above it, so a line through a vertex crosses once or
    twice, not in between), and the crossings, in order along the line, pair up inside / outside
    (even-odd, holes included). Snowdon's 18 sheets: 133k lines, the same runs as GEOS's
    intersection to 1e-14 ft, in 1.6 s against 3.7 s."""
    import numpy as np
    p0, p1 = _edges(poly)
    out = []
    if p0 is None:
        return out
    x0, y0, x1, y1 = poly.bounds
    corners = [(x0, y0), (x0, y1), (x1, y0), (x1, y1)]
    native = _native_spans()
    if native is not None:
        edges0, edges1 = np.ascontiguousarray(p0, np.float64).tobytes(), np.ascontiguousarray(p1, np.float64).tobytes()
    for g in grids:
        d = (math.cos(g.angle), math.sin(g.angle))
        n = (-d[1], d[0])
        off, sh = g.offset * scale, g.shift * scale
        if abs(off) < 1e-12:
            continue
        o = (anchor[0] + g.origin[0] * scale, anchor[1] + g.origin[1] * scale)
        ks = [((c[0] - o[0]) * n[0] + (c[1] - o[1]) * n[1]) / off for c in corners]
        k = np.arange(math.floor(min(ks)), math.ceil(max(ks)) + 1)
        if not len(k):
            continue
        if native is not None:  # the same runs, each edge trying only the lines it crosses (hatch.rs)
            rows, ta, tb = native(edges0, edges1, o, n, d, float(off), float(sh), int(k[0]), len(k))
            if len(rows):
                out.append((g, k, d, n, off, sh, o, np.frombuffer(rows, np.int64), np.frombuffer(ta), np.frombuffer(tb)))
            continue
        s0 = (p0[:, 0] - o[0]) * n[0] + (p0[:, 1] - o[1]) * n[1]
        s1 = (p1[:, 0] - o[0]) * n[0] + (p1[:, 1] - o[1]) * n[1]
        a0 = (p0[:, 0] - o[0]) * d[0] + (p0[:, 1] - o[1]) * d[1]
        a1 = (p1[:, 0] - o[0]) * d[0] + (p1[:, 1] - o[1]) * d[1]
        c = (k * off)[:, None]
        cross = (np.minimum(s0, s1) <= c) & (c < np.maximum(s0, s1))
        with np.errstate(divide="ignore", invalid="ignore"):
            t = a0 + (c - s0) / (s1 - s0) * (a1 - a0) - (k * sh)[:, None]
        t = np.sort(np.where(cross, t, np.inf), axis=1)
        m = cross.sum(1).max()
        if not m:
            continue
        t = t[:, :m - m % 2]
        ta, tb = t[:, 0::2], t[:, 1::2]
        ok = np.isfinite(tb) & (tb > ta)
        rows, cols = np.nonzero(ok)
        out.append((g, k, d, n, off, sh, o, rows, ta[rows, cols], tb[rows, cols]))
    return out


def _native_spans():
    """The extension's hatch_spans, or None without it (RVT_PRT_PY_HATCH=1: numpy's, the reference)."""
    import os
    if os.environ.get("RVT_PRT_PY_HATCH") == "1":
        return None
    try:
        from .. import _native  # type: ignore[attr-defined]
        return _native.hatch_spans
    except (ImportError, AttributeError):
        return None


def hatch(poly, grids, anchor=(0.0, 0.0), scale=1.0):
    """(dashes [(p, q)], dots [p]) of `grids` clipped to the shapely polygon `poly`, all in the
    polygon's units; the pattern's origin at `anchor`, its lengths times `scale`."""
    dashes, dots = [], []
    if poly.is_empty:
        return dashes, dots
    for g, k, d, n, off, sh, o, rows, tas, tbs in _spans(poly, grids, anchor, scale):
        period = sum(g.segments) * scale
        kk = k.tolist()
        for r, ta, tb in zip(rows.tolist(), tas.tolist(), tbs.tolist()):
            kr = kk[r]
            base = (o[0] + kr * (sh * d[0] + off * n[0]), o[1] + kr * (sh * d[1] + off * n[1]))
            if not g.segments or period <= 0:
                dashes.append(((base[0] + ta * d[0], base[1] + ta * d[1]), (base[0] + tb * d[0], base[1] + tb * d[1])))
                continue
            t = math.floor(ta / period) * period
            while t < tb:
                s = t
                for i, seg in enumerate(g.segments):
                    seg *= scale
                    if i % 2 == 0:
                        a, e = max(s, ta), min(s + seg, tb)
                        if seg == 0 and ta <= s <= tb:
                            dots.append((base[0] + s * d[0], base[1] + s * d[1]))
                        elif e > a:
                            dashes.append(((base[0] + a * d[0], base[1] + a * d[1]), (base[0] + e * d[0], base[1] + e * d[1])))
                    s += seg
                t += period
    return dashes, dots


def _link_cut_patterns(path):
    """{material name: [Grid]} of a (linked) file: each material's cut pattern."""
    from ..core import container
    rf = container.open_file(path)
    table = by_id(rf, str(path))
    return {name: table[pid][1] for name, pid in material_cut_patterns(rf, str(path)).items() if pid in table}


@functools.cache
def link_cut_patterns(path):
    from ..core import diskcache
    return diskcache.cached(path, "cut_patterns", ("patterns", "objgraph", "registry"), lambda: _link_cut_patterns(path))
