"""A sheet's page: paper size, title-block fields and viewports, in sheet feet (origin bottom-left)."""
from dataclasses import dataclass, field

from . import views, viewports



@dataclass
class Placed:
    detail: str
    view_name: str
    scale: float
    frame: tuple | None  # x0, y0, x1, y1 on the sheet (feet)
    label_origin: tuple
    label_length: float
    offset: tuple = (0.0, 0.0)
    crop: tuple | None = None  # view coordinates
    view_origin: tuple | None = None
    view_basis: tuple | None = None
    view_id: int | None = None
    view_range: tuple | None = None  # (bottom, column, cut, depth, top) feet
    camera: tuple | None = None  # (origin, horz, vert, viewDir) of a 3D view
    show_title: bool = True
    template_id: int | None = None  # the view's template (m_viewTemplateId)
    reflected: bool = False  # a ceiling plan (looks up)
    halftones: frozenset = frozenset()  # categories drawn in halftone: views.halftones
    transparencies: dict = field(default_factory=dict)  # {category: how much shows through it}: views.transparencies
    discipline: int | None = None  # views.discipline
    hidden_links: frozenset = frozenset()  # linked models (RvtLinkSymbol ids) not shown, and
    halftone_links: frozenset = frozenset()  # those drawn in halftone: views.link_sets
    detail_level: int | None = None  # VIEW_DETAIL_LEVEL (1 coarse, 2 medium, 3 fine): views.detail_level
    phase: tuple | None = None  # (phase index, phase filter's presentations): phases.view_table
    options: frozenset | None = None  # the design options it shows: options.view_shows
    worksets: frozenset | None = None  # the host's worksets it hides: worksets.view_hidden
    title_family: int | None = -1  # the viewport type's view title family; None: the type has none
    title_line: bool = True  # the viewport type's extension line
    depth: tuple | None = None  # (near, far) feet along the looking direction (sections, elevations)
    title: str = ""  # its view's Title on Sheet (m_viewDescription), else its name
    params: dict = field(default_factory=dict)  # its view's project and shared parameters (views.View.params)
    drafting: bool = False  # a drafting view or a legend: no model, grids or levels in it (views.View.kind)
    draw_order: dict = field(default_factory=dict)  # its detail elements' order: views.draw_order
    hidden_elements: frozenset = frozenset()  # Hide in View, Elements: views.hidden_elements
    primary_id: int | None = None  # the view a dependent view is of, which owns what is drawn in it (primitives.owner)


@dataclass
class Sheet:
    number: str
    name: str
    fields: dict
    size: tuple  # width, height (feet)
    viewports: list = field(default_factory=list)
    view_id: int | None = None  # the sheet's own view (owner of its viewports, schedules and notes)
    drawing_id: int | None = None  # its view's m_dbDrawingId (its viewports' m_dbDrawingId)
    scheduled: bool = True  # "Appears In Sheet List"
    custom: dict = field(default_factory=dict)  # {parameter element id: value}: views.View.params (sheetparams names them)
    left: float = 0.0  # the paper's left edge, sheet feet: below 0 for a title block drawn left of its origin (_paper)
    bottom: float = 0.0  # the paper's bottom edge, sheet feet (_paper); size[1] is its top
    revisions: tuple = ()  # its revisions' ids (views.View.revisions)
    draw_order: dict = field(default_factory=dict)  # its own view's detail elements' order: views.draw_order
    hidden_elements: frozenset = frozenset()  # hidden on the sheet itself: views.hidden_elements

    def as_viewport(self):
        """The sheet as a 1:1 'viewport' of itself, so sheet-owned notes, lines and images go
        through the same placement as a view's."""
        w, h = self.size
        return Placed("", "", 1.0, None, (0, 0), 0, (0.0, 0.0), (self.left, self.bottom, self.left + w, h), (0.0, 0.0, 0.0),
                      ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)), self.view_id, draw_order=self.draw_order,
                      hidden_elements=self.hidden_elements)


def _paper(title_block):
    """A sheet's paper (left edge, bottom edge, (width, top)) in feet: its title block's extent
    where that measures a paper size (an A3 cover's frame drawn 2.5 mm right of and 1 mm below the
    sheet origin, Revit's page the A3 of its frame); else from the sheet origin, or from its left
    edge where that lies left of the origin (Golden Nugget's, whose origin is the paper's lower
    right; corner marks drawn left of it). Without one, a working page that the printed page is
    then fitted to (render.fit_to_content: Revit's page for such a sheet is its content and a
    margin)."""
    from ..elements.titleblock import is_paper_size
    ext = title_block.extent if title_block is not None else None
    if ext is None:
        return 0.0, 0.0, (3.5, 2.5)
    x0, y0, x1, y1 = ext
    if is_paper_size(ext):
        return x0, y0, (x1 - x0, y1)
    left = min(x0, 0.0)
    return left, 0.0, (x1 - left, y1)


# what sheets reads by: its own, the views', viewports' and title blocks' decoders (titleblock.MODULES)
MODULES = ("layout", "views", "viewports", "titleblock", "images", "pens", "objgraph", "registry")


def sheets(rf, path):
    """The model's sheets, their viewports and paper, kept on disk: read from the file's records
    on every print, they were most of what a warm one read them for (a warm print reads none:
    tests/integration/test_warm_print.py)."""
    from ..core import diskcache
    return diskcache.cached(path, "sheets", MODULES, lambda: _sheets(rf, path))


def _sheets(rf, path):
    all_views = views.read(rf, path)
    by_viewport = {vid: v for v in all_views if not v.sheet for vid in v.sheet_viewport_ids}
    # a legend, placed on any number of sheets, names none of its viewports: found by its own id
    by_id = {v.element_id: v for v in all_views if v.kind == "DBViewLegend"}
    vps = viewports.read(rf, path)
    out = {}
    for sv in all_views:
        if not sv.sheet or sv.sheet["number"] in out:
            continue
        placed = []
        for vp in vps:
            if vp.drawing_id != sv.drawing_id:
                continue
            frame = None
            if vp.crop:
                x0, y0, x1, y1 = vp.crop
                ox, oy = vp.offset[0], vp.offset[1]
                frame = (ox + x0 * vp.scale, oy + y0 * vp.scale, ox + x1 * vp.scale, oy + y1 * vp.scale)
            view = by_viewport.get(vp.element_id) or by_id.get(vp.view_id)
            placed.append(Placed(vp.detail, view.name if view else f"view {vp.view_id}", vp.scale, frame,
                                 vp.label_origin[:2], vp.label_length, vp.offset[:2], vp.crop,
                                 vp.view_origin, vp.view_basis, vp.view_id, view.view_range if view else None,
                                 view.camera if view else None, vp.show_title, view.template_id if view else None, vp.reflected,
                                 title_family=vp.title_family, title_line=vp.title_line, depth=vp.depth,
                                 title=(view.description or view.name) if view else "", params=view.params if view else {},
                                 drafting=view is not None and view.kind in ("DBViewAnonDrafting", "DBViewLegend"),
                                 primary_id=view.primary_id if view else None))
        out[sv.sheet["number"]] = Sheet(sv.sheet["number"], sv.name, sv.sheet, None, sorted(placed, key=lambda p: p.detail),
                                         sv.element_id, sv.drawing_id, sv.scheduled, sv.params,
                                         revisions=tuple(sv.revisions))
    sheets_ = [out[k] for k in sorted(out)]
    from ..elements import titleblock
    tbs = titleblock.for_sheets(rf, path, sheets_)
    for s in sheets_:
        s.left, s.bottom, s.size = _paper(tbs.get(s.number))
    return sheets_


# the views that print on their own, by their record's class, as Revit's exports name their kinds;
# a DBViewSection's viewer, Section or InteriorElevArrow, tells a section from an elevation
VIEW_KINDS = {"DBViewPlan": "Floor Plan", "DBViewSection": "Section", "DBView3d": "3D View",
              "DBViewAnonDrafting": "Drafting View"}


def view_kind(kind, reflected=False, viewer_class=None):
    """The kind of view Revit names in its exports: "Floor Plan", "Ceiling Plan", "Section",
    "Elevation", "3D View", "Drafting View"; None for one that does not print on its own."""
    if kind == "DBViewPlan" and reflected:
        return "Ceiling Plan"
    if kind == "DBViewSection" and viewer_class == "InteriorElevArrow":
        return "Elevation"
    return VIEW_KINDS.get(kind)


def view_sheets(rf, path):
    """Each view that prints on its own (plans, ceiling plans, sections, elevations, 3D views and
    drafting views; not templates) as a Sheet of its own, as Revit prints a view: no title block
    and no view title, the view at its scale, its page what it draws (render.fit_to_content), cut
    by its crop region where that is on. Numbered "<kind> - <name>" (view_kind), as Revit names a
    view's exported file, since a floor plan and a ceiling plan share their level's name (test02's
    "Level 1"); a second of the same kind and name gets " (2)"."""
    from ..core import objgraph
    all_views = views.read(rf, path)
    frames = viewports.viewer_frames(path, {v.element_id for v in all_views if v.kind in VIEW_KINDS})
    bodies = objgraph.channel_bodies(path, 102)
    classes = {e: c for c, es in objgraph._class_index(path).items() for e in es}
    out, seen = [], {}
    for v in all_views:
        if v.sheet or v.is_template or v.kind not in VIEW_KINDS or v.element_id not in frames or not v.scale:
            continue
        origin, basis, crop, depth, reflected = frames[v.element_id]
        viewer = objgraph.ref((objgraph.root(path, bodies[v.element_id]) or {}).get("m_viewerId")) \
            if v.element_id in bodies else None
        label = f"{view_kind(v.kind, reflected, classes.get(viewer))} - {v.name}"
        seen[label] = seen.get(label, 0) + 1
        if seen[label] > 1:
            label += f" ({seen[label]})"
        s = v.scale
        x0, y0, x1, y1 = crop
        offset = (-x0 * s, -y0 * s)  # the crop's lower left at the sheet's origin
        frame = (0.0, 0.0, (x1 - x0) * s, (y1 - y0) * s)
        placed = Placed("", v.name, s, frame, (0.0, 0.0), 0.0, offset, crop, origin, basis, v.element_id, v.view_range,
                        v.camera, False, v.template_id, reflected, depth=depth, title=v.description or v.name,
                        params=v.params, drafting=v.kind == "DBViewAnonDrafting", primary_id=v.primary_id)
        out.append(Sheet(label, "", {}, frame[2:], [placed], None, None, False, v.params))
    return out
