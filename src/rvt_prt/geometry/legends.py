"""Legend components: the family types a legend shows, each drawn as an elevation or a plan of it.

A LegendComponent (m_ownerDBViewId: its legend; m_componentType: the type it shows; m_origin;
m_detailLevel, 0 the legend's own; m_componentViewType -7 an elevation, -8 a plan) names in
m_legendComponentInstId a LegendComponentGRepHolder, whose saved graphics (channel 103) are the
type's as that view of it shows them: turned to face +z, an elevation's height along y. The
component's own saved graphics are an instance of the holder's, with its placement in the legend:
no more is needed to place it. An MEP model's elbow, at 1:50 on six sheets with Revit's prints,
has its ends within 0.05 pt of Revit's, and takes its legend's detail level (coarse: one line, not
its solids).

A model holds hundreds of LegendComponents without a view or graphics (Snowdon Architectural 321
of 328: the types' previews), which are not read.

The holders' texts (GRichText: a receptacle's "GFCI") are not drawn: five of the seven in Snowdon
Electrical's legends carry the bit of what Revit does not print (savedgraphics.GINFO_NOT_PRINTED),
the types' own graphics have none, and no Revit print of one is at hand.
"""
from typing import NamedTuple

import numpy as np

MODULES = ("legends", "sections", "linkgeom", "views")


class Component(NamedTuple):
    element_id: int
    category: int  # its type's BuiltInCategory, 0 where unread
    segments: np.ndarray  # (n, 2, 2) legend x / y, feet: hidden lines removed
    styles: list  # each segment's graphics style (GStyleElem id), or None


def read(rf, path):
    """{legend view id: [Component]}, disk-cached against the decoders' source."""
    from ..core import diskcache
    from ..elements import savedgraphics
    return diskcache.cached(path, "legends", MODULES + savedgraphics.MODULES, lambda: _read(rf, path))


def _read(rf, path):
    from ..core import objgraph
    from ..elements import gelements, savedgraphics
    from ..model import views
    legends = set(objgraph._class_index(path).get("DBViewLegend", ()))
    if not legends:
        return {}
    found = []
    for eid, g in objgraph.elements(path, ("LegendComponent",)):
        f = g.objects[0].fields
        view = objgraph.ref(f.get("m_ownerDBViewId"))
        if view in legends:
            found.append((eid, view, objgraph.ref(f.get("m_componentType")), f.get("m_detailLevel")))
    if not found:
        return {}
    link, styles, categories = savedgraphics.Link(path), savedgraphics._style_categories(path), gelements.categories(path)
    out = {}
    for eid, view, kind, detail in found:
        placed = link.instance(eid)
        if placed is None or link.graph(placed[0]) is None:
            continue
        prims, meshes = savedgraphics._symbol(link, placed[0], styles)
        saved = savedgraphics.Saved(path, {eid: placed}, {placed[0]: prims}, meshes)
        segments, of = lines(saved, eid, detail or views.detail_level(rf, path, view))
        if len(segments):
            out.setdefault(view, []).append(Component(eid, categories.get(kind) or 0, segments, of))
    return out


def lines(saved, tag, detail=None):
    """(segments (n, 2, 2), [style]) of a component seen from +z, its hidden lines removed as an
    elevation's are (sections._visible)."""
    from . import sections
    place = np.eye(4)
    height = saved._points(saved.instances[tag][0]) @ saved.instances[tag][1][2, :3] + saved.instances[tag][1][2, 3]
    if len(height):
        place[2, 3] = -1.0 - height.max()  # all of it beyond the view plane: a component is not cut
    drawn = saved.plan(tag, place, 0.0, -1e4, None, None, (1.0, 0.0, 0.0), detail, cut_only_through=True)
    if drawn is None or not drawn[1]:
        return np.zeros((0, 2, 2)), []
    m, groups = drawn
    segments = np.concatenate([world for world, _local, _cut, _style in groups])
    owners = [style for world, _local, _cut, style in groups for _ in range(len(world))]
    parts = sections._visible(segments, sections._solids(saved, tag, m, detail), [], owners)
    pieces = [(np.asarray(piece, dtype=float), style) for style, several in parts for piece in several]
    if not pieces:
        return np.zeros((0, 2, 2)), []
    return np.stack([p for p, _style in pieces]), [style for _p, style in pieces]
