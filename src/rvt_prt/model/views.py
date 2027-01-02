"""Views and sheets, from each view's record (a DBView* object graph, channel 102).

DBView: m_viewName, m_viewDescription, m_dbDrawingId, m_scale (1 / drawing scale),
m_sheetViewportElemId (a list, m_sheetViewportElemIds, before Revit 2023), m_origin / m_horzDir /
m_vertDir / m_viewDir, m_viewTemplateId, m_isTemplate. A sheet's view (catalogued as
DBViewDrafting) adds m_sheetNumber, m_date, m_drawnBy, m_checkedBy, m_designedBy, m_approvedBy,
m_issueDate. DBViewPlan adds its view range: m_bottomClipElev, m_columnSymbolElev, m_cutPlaneElev,
m_levelBelowElev, m_topClipElev (an unlimited plane is stored as 1e9). Visibility/Graphics' hidden
categories are IckyExcludedCategoriesSetPtrWrapper.m_categoryIds. A sheet's project and shared
parameters are its graph's ParamValueSetAString / ParamValueSetInt m_paramSet entries
[{m_paramId, m_value}] whose id is a parameter element's (positive; built-in parameters are
negative): Snowdon's "Sheet Group" and "Sheet Sort" (model/sheetparams.py names them).

A drafting view placed on a sheet is a DBViewAnonDrafting record, a sheet's own view DBViewDrafting
(every sheet's, in Snowdon HVAC and Architectural 2024, test02, testfamily and two MEP models of 39
and 226 sheets, whose 41 schematics each are DBViewAnonDrafting). A drafting view keeps a plan's
camera (m_origin at 0, m_viewDir up), but shows no model: only its own detail lines, text, regions
and detail components.
"""
import functools
from dataclasses import dataclass, field

SHEET_FIELDS = ("number", "date", "drawn_by", "checked_by", "designed_by", "approved_by", "issue_date")
_SHEET_KEYS = ("m_sheetNumber", "m_date", "m_drawnBy", "m_checkedBy", "m_designedBy", "m_approvedBy", "m_issueDate")
_RANGE_KEYS = ("m_bottomClipElev", "m_columnSymbolElev", "m_cutPlaneElev", "m_levelBelowElev", "m_topClipElev")
UNLIMITED = 1e5  # feet


@dataclass
class View:
    element_id: int  # the view's own id
    name: str
    description: str
    sheet: dict = field(default_factory=dict)  # SHEET_FIELDS of a sheet's view, else empty
    drawing_id: int | None = None  # m_dbDrawingId
    scale: float | None = None  # m_scale, 1 / drawing scale
    sheet_viewport_ids: tuple = ()  # m_sheetViewportElemId (m_sheetViewportElemIds before Revit 2023)
    view_range: tuple | None = None  # DBViewPlan: (bottom, column symbol, cut, view depth, top) elevations, feet
    camera: tuple | None = None  # (m_origin, m_horzDir, m_vertDir, m_viewDir)
    template_id: int | None = None  # m_viewTemplateId
    is_template: bool = False
    hidden_categories: frozenset = frozenset()  # Visibility/Graphics: BuiltInCategory ids hidden
    revisions: tuple = ()  # a sheet's m_explicitlyPresentRevisionIds
    scheduled: bool = True  # a sheet's m_bScheduled ("Appears In Sheet List")
    params: dict = field(default_factory=dict)  # {parameter element id: str or int}: its project and shared parameters
    kind: str = ""  # its record's class: DBViewPlan, DBViewSection, DBViewAnonDrafting (a drafting view) ...
    primary_id: int | None = None  # m_primaryViewId: the view a dependent view is of


def _sheet_params(g):
    """{parameter element id: value} of a sheet's project and shared parameters: strings and
    integers (Yes/No among them). Numbers with units (ParamValueSetDouble) are left out: their
    units are not read."""
    out = {}
    for o in g.objects:
        if o.name in ("ParamValueSetAString", "ParamValueSetInt"):
            for e in o.fields.get("m_paramSet", []):
                pid = (e.get("m_paramId") or {}).get("m_id", {}).get("m_id64")
                value = e.get("m_value")
                if isinstance(pid, int) and pid > 0 and isinstance(value, (str, int)) and not isinstance(value, bool):
                    out.setdefault(pid, value)
    return out


def _view(eid, g):
    from ..core import objgraph
    f = g.objects[0].fields
    sheet = {}
    if f.get("m_sheetNumber"):
        sheet = {k: f.get(m, "") for k, m in zip(SHEET_FIELDS, _SHEET_KEYS)}
    vr = None
    if all(isinstance(f.get(k), float) for k in _RANGE_KEYS):
        vals = tuple(f[k] for k in _RANGE_KEYS)
        vr = tuple(min(v, UNLIMITED) if v > 0 else max(v, -UNLIMITED) for v in vals)
    cam = None
    if all(isinstance(f.get(k), list) for k in ("m_origin", "m_horzDir", "m_vertDir", "m_viewDir")):
        cam = tuple(tuple(f[k]) for k in ("m_origin", "m_horzDir", "m_vertDir", "m_viewDir"))
    hidden = frozenset()
    for o in g.objects:
        if o.name == "IckyExcludedCategoriesSetPtrWrapper":
            hidden = frozenset(e["m_id"]["m_id64"] for e in o.fields.get("m_categoryIds", []))
            break
    return View(eid, f.get("m_viewName", ""), f.get("m_viewDescription", ""), sheet,
                objgraph.ref(f.get("m_dbDrawingId")), f.get("m_scale"), tuple(r for r in map(objgraph.ref, [f.get("m_sheetViewportElemId")] + f.get("m_sheetViewportElemIds", [])) if r),
                vr, cam, objgraph.ref(f.get("m_viewTemplateId")), bool(f.get("m_isTemplate")), hidden,
                tuple(objgraph.ref(r) for r in f.get("m_explicitlyPresentRevisionIds", []) if objgraph.ref(r)),
                f.get("m_bScheduled", True) is not False, _sheet_params(g), g.objects[0].name,
                primary_id=objgraph.ref(f.get("m_primaryViewId")))


def _read(rf, path):
    from ..core import objgraph
    return [_view(eid, g) for eid, g in objgraph.elements(path, ("DBView*",))
            if g.objects[0].name not in ("DBViewType",)]


MODULES = ("views", "objgraph", "registry")


def _disk(name, fn):
    @functools.cache
    def wrapper(rf, path):
        from ..core import diskcache
        return diskcache.cached(path, name, MODULES, lambda: fn(rf, path))
    wrapper.__doc__ = fn.__doc__
    return wrapper


read = _disk("views_read", _read)


def _all_hidden_categories(rf, path):
    return {v.element_id: v.hidden_categories for v in read(rf, path) if v.hidden_categories}


all_hidden_categories = functools.cache(_all_hidden_categories)


def hidden_categories(rf, path, view_id):
    """BuiltInCategory ids a view hides (Visibility/Graphics, IckyExcludedCategoriesSetPtrWrapper
    .m_categoryIds). The view's own list is what prints (Snowdon's parking ceiling plan hides
    Parking, Site and Lighting Fixtures in its own 94, which its template's 255 do not); a view
    with none takes its template's."""
    if view_id is None:
        return frozenset()
    return all_hidden_categories(rf, path).get(view_id, frozenset())


def _all_halftones(path):
    from ..core import objgraph
    out = {}
    for eid, g in objgraph.elements(path, ("DBView*",)):
        for o in g.objects:
            if o.name == "GraphicOverrides":
                ids = frozenset(e["m_id"]["m_id64"] for e in o.fields.get("m_halftones") or [])
                if ids:
                    out[eid] = ids
                break
    return out


@functools.cache
def all_halftones(path):
    from ..core import diskcache
    return diskcache.cached(path, "view_halftones", MODULES, lambda: _all_halftones(path))


def halftones(path, view_id, template_id=None):
    """The categories a view draws in halftone (Visibility/Graphics, GraphicOverrides.m_halftones),
    its template's where it lists none: the view's own list is a copy of its template's."""
    every = all_halftones(str(path))
    return every.get(view_id) or every.get(template_id) or frozenset()


def _all_transparencies(path):
    from ..core import objgraph
    out = {}
    for eid, g in objgraph.elements(path, ("DBView*",)):
        for o in g.objects:
            if o.name == "GraphicOverrides":
                sheer = {e["first"]["m_id"]["m_id64"]: min(e["second"], 100) / 100
                         for e in o.fields.get("m_surfacesTransparency") or [] if e["second"] > 0}
                if sheer:
                    out[eid] = sheer
                break
    return out


@functools.cache
def all_transparencies(path):
    from ..core import diskcache
    return diskcache.cached(path, "view_transparencies", MODULES, lambda: _all_transparencies(path))


def transparencies(path, view_id, template_id=None):
    """{category: how much of what lies behind its surfaces shows, above 0 to 1} a view sets
    (Visibility/Graphics, GraphicOverrides.m_surfacesTransparency, in percent); its template's
    where it lists none, as halftones."""
    every = all_transparencies(str(path))
    return every.get(view_id) or every.get(template_id) or {}


VIEW_DETAIL_LEVEL, VIEW_DISCIPLINE = -1011002, -1005163  # BuiltInParameter: 1 coarse, 2 medium, 3 fine


def _int_params(rf, path):
    """{view id: ({parameter id: value}, template id, parameter ids its template does not set)}
    of every view, from its record's object graph (channel 102): DBView.m_pParamValueSetInt
    -> ParamValueSetInt.m_paramSet [{m_paramId, m_value}], m_viewTemplateId and
    m_nonPropagatedTemplateParamIds."""
    from ..core import objgraph
    out = {}
    for eid, g in objgraph.elements(path, ("DBView*",)):
        f = g.objects[0].fields
        params = {}
        for o in g.objects:
            if o.name == "ParamValueSetInt":
                params = {e["m_paramId"]["m_id"]["m_id64"]: e["m_value"] for e in o.fields.get("m_paramSet", [])}
                break
        template = (f.get("m_viewTemplateId") or {}).get("m_id", {}).get("m_id64")
        own = frozenset(e["m_id"]["m_id64"] for e in f.get("m_nonPropagatedTemplateParamIds", []) if isinstance(e, dict))
        out[eid] = (params, template if template is not None and template >= 0 else None, own)
    return out


@functools.cache
def int_params(rf, path):
    from ..core import diskcache
    return diskcache.cached(path, "view_int_params", MODULES + ("objgraph", "registry"), lambda: _int_params(rf, path))


def _int_param(rf, path, view_id, param):
    """A view's integer parameter, its template's where the template sets it, else None when not stored."""
    views = int_params(rf, path)
    hit = views.get(view_id)
    if hit is None:
        return None
    params, template, own = hit
    t = views.get(template) if template is not None else None
    if t is not None and param not in t[2] and param in t[0]:
        return t[0][param]
    return params.get(param)


# what a template sets or leaves to its views (m_nonPropagatedTemplateParamIds): the visual style,
# the model and annotation categories' and the filters' tabs of Visibility/Graphics. Named by what
# differs between 749 views and their templates in eight models: the style and the filters only
# where the template leaves theirs out.
VIEW_STYLE, VIEW_MODEL, VIEW_ANNOTATION, VIEW_FILTERS = -1005131, -1006961, -1006962, -1006964


def ruled_by(rf, path, view_id, *params):
    """The template whose settings a view has for all of `params`, or None where it has its own.
    The view keeps a copy of them that can be out of date: an MEP model's coordination plan still
    hid Ducts and Duct Fittings in its own, and lacked a filter's transparency, where its template
    (and the print) did not."""
    views = int_params(rf, path)
    template = views.get(view_id, ({}, None, ()))[1]
    if template is None or template not in views or any(p in views[template][2] for p in params):
        return None
    return template


def detail_level(rf, path, view_id):
    """A view's detail level (1 coarse, 2 medium, 3 fine), None when not stored."""
    return _int_param(rf, path, view_id, VIEW_DETAIL_LEVEL)


def discipline(rf, path, view_id):
    """A view's discipline, one of ViewDiscipline's values (Architectural 1, Structural 2,
    Mechanical 4, Electrical 8, Plumbing 16, Coordination 4095), None when not stored."""
    return _int_param(rf, path, view_id, VIEW_DISCIPLINE)


def _all_link_sets(path):
    from ..core import objgraph
    out = {}
    for eid, g in objgraph.elements(path, ("DBView*",)):
        for o in g.objects:
            if o.name == "RvtLinkOverrides":
                sets = tuple(frozenset(objgraph.ref(e) for e in o.fields.get(k) or []) for k in ("m_invisibleSet", "m_halftoneSet"))
                if any(sets):
                    out[eid] = sets
                break
    return out


@functools.cache
def all_link_sets(path):
    from ..core import diskcache
    return diskcache.cached(path, "view_link_sets", MODULES, lambda: _all_link_sets(path))


def link_sets(path, view_id, template_id=None):
    """(hidden, halftone): the linked models (RvtLinkSymbol ids) a view hides, and those it draws
    in halftone (Visibility/Graphics > Revit Links: RvtLinkOverrides), its template's where it
    has neither."""
    every = all_link_sets(str(path))
    return every.get(view_id) or every.get(template_id) or (frozenset(), frozenset())


def hidden_elements(path, view_id):
    """The ids of the elements a view hides one by one (Hide in View > Elements: the view's
    HiddenElementsViewSettings m_hiddenElements). Its m_foreignElements, elements of a linked
    model, are not read. Snowdon Architectural's wall legend hides the three check dimensions
    beside its frame so."""
    return all_hidden_elements(path).get(view_id, frozenset())


@functools.cache
def all_hidden_elements(path):
    from ..core import diskcache
    return diskcache.cached(path, "hidden_elements", MODULES + ("objgraph", "registry"), lambda: _hidden_elements(path))


def _hidden_elements(path):
    from ..core import objgraph
    out = {}
    for eid, g in objgraph.elements(path, ("DBView*",)):
        ids = {objgraph.ref(x) for o in g.objects if o.name == "HiddenElementsViewSettings"
               for x in o.fields.get("m_hiddenElements", [])}
        if ids - {None}:
            out[eid] = frozenset(ids - {None})
    return out


def draw_order(path, view_id):
    """{element id: (place, place in its group)} of a view's detail elements in the order Revit
    draws them, back to front: the view's DrawOrderMgr m_aDrawOrder (detail lines, detail
    components, filled regions, groups; an element sent to back first), a group's members in its
    own order (ElementGroup m_oDrawOrderIds -> ElementIdArrWrap m_elementIdArr) at the group's
    place. Elements it does not list (annotation symbols, those drawn since it was last set, a
    region's boundary lines) are not here: drawn in front of those it lists (detail_rank). In a
    39-sheet MEP model's earth bonding drafting view, its three earth bars come first and the
    cables Revit draws over them after; its schematics' views list none of their 450 lines and 302
    symbols."""
    return draw_orders(path).get(view_id, {})


@functools.cache
def draw_orders(path):
    """draw_order of every view of the file, read once into the disk cache: read for each print,
    the file's element records were held through it (186 MB of a 156 MB MEP model's)."""
    from ..core import diskcache
    return diskcache.cached(path, "draw_orders", MODULES + ("objgraph", "registry"), lambda: _draw_orders(path))


def _draw_orders(path):
    from ..core import objgraph
    lists, groups = {}, {}
    for eid, g in objgraph.elements(path, ("DBView*",)):
        mgr = next((o for o in g.objects if o.name == "DrawOrderMgr"), None)
        ids = [objgraph.ref(x) for x in mgr.fields.get("m_aDrawOrder", [])] if mgr is not None else []
        if ids:
            lists[eid] = ids
    for eid, g in objgraph.elements(path, ("ElementGroup",)):
        j = g.target(0, g.objects[0].fields.get("m_oDrawOrderIds"))
        if j is not None:
            groups[eid] = [objgraph.ref(x) for x in g.objects[j].fields.get("m_elementIdArr", [])]
    out = {}
    for view, ids in lists.items():
        order = out[view] = {}

        def place(ids, at, depth=0, order=order):
            for k, eid in enumerate(ids):
                if eid is None or eid in order:
                    continue
                order[eid] = (at if at is not None else k, k if at is not None else 0)
                if depth < 4 and eid in groups:
                    place(groups[eid], order[eid][0], depth + 1)

        place(ids, None)
    return out


def detail_rank(order, element_id, kind=0):
    """The key a view's detail element of `kind` (0 a filled region, 1 a detail line, 2 a detail or
    annotation family instance) is drawn in order by (draw_order): those the view's list holds
    first, in its order; the rest after them, regions under lines and families, each by id. By
    id alone, a legend's filled region made after the symbol inside it covered it, where Revit's
    print draws it behind (a 39-sheet MEP model's legend of schematic symbols). Lines and families
    go by id together: a breaker symbol's mask cuts the cable drawn before it, and a fire alarm
    panel's does not hide the loop drawn over it after, in the same model's schematics."""
    at = order.get(element_id) if element_id is not None else None
    return (0, *at) if at is not None else (1, min(kind, 1), element_id if element_id is not None else 0)
