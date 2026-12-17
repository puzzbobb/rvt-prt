"""Revit's View/Sheet Sets, the sets its Print dialog saves ("Selected views/sheets").

ViewSheetSet: m_name, m_orderedViewSheetList {m_dbDrawingIds: the members' drawings, each a
sheet's or a view's m_dbDrawingId, m_isAutomatic, m_sheetOrganizationId, m_viewOrganizationId}.
Snowdon HVAC's two: "HVAC Sheets", its 17 sheets; "HVAC Only", 16 sheets and 24 views (plans,
ceiling plans, elevations, a 3D view), every member found among the sheets' and the views' drawings.
"""
from dataclasses import dataclass


@dataclass
class SheetSet:
    name: str
    drawing_ids: tuple  # its members' m_dbDrawingId, in its order


def read(path):
    """[SheetSet] of the model, by name."""
    from ..core import objgraph
    out = []
    for _eid, g in objgraph.elements(path, ("ViewSheetSet",)):
        f = g.objects[0].fields
        listed = f.get("m_orderedViewSheetList") or {}
        ids = tuple(r for r in (objgraph.ref(x) for x in listed.get("m_dbDrawingIds", [])) if r)
        out.append(SheetSet(f.get("m_name", ""), ids))
    return sorted(out, key=lambda s: s.name.casefold())


def members(sheet_set, sheets, view_sheets, view_drawings):
    """(sheet numbers, views) of a SheetSet: the sheets (layout.Sheet) and the views printed on
    their own (layout.view_sheets) whose drawings it lists. `view_drawings`: {view id: its
    m_dbDrawingId}."""
    ids = set(sheet_set.drawing_ids)
    numbers = [s.number for s in sheets if s.drawing_id in ids]
    views = [v for v in view_sheets if view_drawings.get(v.viewports[0].view_id) in ids]
    return numbers, views
