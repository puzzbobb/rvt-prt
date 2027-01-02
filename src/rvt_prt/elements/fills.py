"""Filled regions and the line styles of curves (Snowdon HVAC: the M001 page shadows, M000's box
and its shadow), from the records' object graphs (channel 102).

- FilledRegion: m_ownerDBViewId, m_sketchId (its VarSketch), m_attrId (its type,
  FilledRegionAttributes; -1 on a masking region), m_bMasking.
- Boundary: the CurveElems whose SketchMembership.m_groupId is the sketch.
- Colour: the type's m_lineAndTextAttr.m_categoryId (a subcategory) -> its projection graphics
  style's GStyle.m_color ("Solid Gray" 192, 192, 192, as Revit prints it). A masking region
  fills white.
- Line weight: that subcategory's projection pen, which its hatching is drawn in (pen 1, 0.354 pt
  in a 39-sheet MEP model's prints, 0.24 in Snowdon's).
- Pattern: the type's m_fillPatternElemId, a FillPatternElem: one with grids (patterns.py) hatches
  the region in its colour, sized on paper (FillPattern m_fpTarget 0, a drafting pattern) or
  with the view (1, a model pattern); one without (Solid fill) fills it.
- Background: the type's m_background, 0 opaque (a hatched region hides what is under it), 1
  transparent (an MEP model's "out of scope" hatching over a CAD floor plan, of the first kind).
- A curve's line style is its curve's m_GInfo.m_categoryId (a GStyleElem; annotations.curve_style); -2000064 is
  OST_InvisibleLines, which Revit does not print (the shadows' boundaries).
"""
import functools
from dataclasses import dataclass

INVISIBLE = -2000064


@dataclass
class Region:
    element_id: int
    owner_view: int
    colour: tuple
    curve_ids: list
    grids: list | None = None  # its fill pattern's patterns.Grid, None for a solid fill
    model_pattern: bool = False  # the pattern's lengths are model lengths, scaled with the view
    opaque: bool = False  # its hatching hides what is under it (its type's Background)
    pen: int | None = None  # its hatching's annotation pen (its type's Line Weight)


@functools.cache
def curve_info(rf, path):
    """{CurveElem id: (style id, sketch id)}."""
    from ..core import objgraph
    from .annotations import curve_object, curve_style
    out = {}
    for eid, g in objgraph.elements(path, ("CurveElem",)):
        curve = curve_object(g)
        sketch = next((o for o in g.objects if o.name == "SketchMembership"), None)
        style = curve_style(g, curve) if curve else None
        out[eid] = (style, objgraph.ref(sketch.fields.get("m_groupId")) if sketch else None)
    return out


MODULES = ("fills", "annotations", "patterns", "pens", "objgraph", "registry")


def invisible_curves(rf, path):
    """The CurveElems drawn in <Invisible lines>, kept on disk."""
    from ..core import diskcache
    return diskcache.cached(path, "invisible_curves", MODULES, lambda: _invisible_curves(rf, path))


def _invisible_curves(rf, path):
    from ..model import pens
    cats = pens.style_categories(str(path))
    return {c for c, (s, _k) in curve_info(rf, path).items() if s is not None and cats.get(s, (None,))[0] == INVISIBLE}


def read(rf, path):
    """[Region] of the model's filled regions, kept on disk."""
    from ..core import diskcache
    return diskcache.cached(path, "filled_regions", MODULES, lambda: _read(rf, path))


def _read(rf, path):
    from ..core import objgraph
    from ..model import pens
    info = curve_info(rf, path)
    colours = pens.style_colours(str(path))
    weights = pens.category_pens(str(path))
    projection = {cat: sid for sid, (cat, kind) in pens.style_categories(str(path)).items() if kind == pens.PROJECTION}
    from . import patterns
    types = {eid: g.objects[0].fields for eid, g in objgraph.elements(path, ("FilledRegionAttributes",))}
    grids = patterns.by_id(rf, path)
    model = {eid: any(o.fields.get("m_fpTarget") == 1 for o in g.objects if o.name == "FillPattern")
             for eid, g in objgraph.elements(path, ("FillPatternElem",))}
    by_sketch = {}  # {sketch id: [its curves]}: scanning every curve for each region was 4.6 s of a 39-sheet MEP model's
    for c, (_s, k) in info.items():
        by_sketch.setdefault(k, []).append(c)
    out = []
    for eid, g in objgraph.elements(path, ("FilledRegion",)):
        f = g.objects[0].fields
        sketch, type_id = objgraph.ref(f.get("m_sketchId")), objgraph.ref(f.get("m_attrId"))
        colour, pattern, pen = (1.0, 1.0, 1.0), None, None
        if type_id is not None and not f.get("m_bMasking"):
            cat = objgraph.ref((types.get(type_id, {}).get("m_lineAndTextAttr") or {}).get("m_categoryId"))
            colour = colours.get(projection.get(cat), (0.0, 0.0, 0.0))
            pen = weights.get(cat, {}).get(pens.PROJECTION)
            pattern = objgraph.ref(types.get(type_id, {}).get("m_fillPatternElemId"))
        out.append(Region(eid, objgraph.ref(f.get("m_ownerDBViewId")), colour, by_sketch.get(sketch, []),
                          grids.get(pattern, (None, None))[1], model.get(pattern, False), types.get(type_id, {}).get("m_background") == 0, pen))
    return out
