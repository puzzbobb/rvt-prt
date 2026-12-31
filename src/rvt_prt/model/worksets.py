"""Worksets: which elements a view shows, by the workset they are on (core/partitions.py).

A view's choices are its WorksetVisibilityViewSettings object, `m_worksetVisibilityPGUIDMap`
[{first: {m_guid: GUID}, second: shown}], each workset by its GUID in the file's PartitionTable;
its template's where the view has none. A workset it names as not shown is hidden in it; one it
does not name takes the workset's own setting, "Visible in all views": hidden where the file's
WorksetVisibilitySettingsElem lists it in m_invisibleWorksets (that MEP model's coordination
workset, 1,204 pipes, ducts and plant, which its lighting plans do not name and Revit leaves out
of them). A 156 MB workshared MEP model's plans each hide most of its systems'
worksets (a fire-system plan 18 of 29): Revit's exports of them leave out the other systems'
equipment and ductwork (its solar panels print on the roof plan alone), which they had drawn.
"""
import functools

from ..core import diskcache, objgraph
from ..core import partitions as table

MODULES = ("worksets", "objgraph", "registry")  # the table is read each print (core/partitions.py)


def _views(path):
    """{view id: (frozenset of the GUIDs it hides, frozenset of those it names, its template id)}."""
    out = {}
    for eid, g in objgraph.elements(path, ("DBView*",)):
        hide, named = set(), set()
        for o in g.objects:
            if o.name == "WorksetVisibilityViewSettings":
                for e in o.fields.get("m_worksetVisibilityPGUIDMap", []) or []:
                    guid = e.get("first", {}).get("m_guid", {}).get("m_guid") if isinstance(e, dict) else None
                    if isinstance(guid, bytes):
                        named.add(guid)
                        if not e.get("second", True):
                            hide.add(guid)
                break
        out[eid] = (frozenset(hide), frozenset(named), objgraph.ref(g.objects[0].fields.get("m_viewTemplateId")))
    return out


@functools.cache
def views(path):
    return diskcache.cached(path, "worksets_views", MODULES, lambda: _views(path))


def _hidden_by_default(path):
    """The GUIDs of the worksets not visible in all views (m_invisibleWorksets)."""
    out = set()
    for _eid, g in objgraph.elements(path, ("WorksetVisibilitySettingsElem",)):
        for e in g.objects[0].fields.get("m_invisibleWorksets") or []:
            guid = e.get("m_guid", {}).get("m_guid") if isinstance(e, dict) else None
            if isinstance(guid, bytes):
                out.add(guid)
    return frozenset(out)


@functools.cache
def hidden_by_default(path):
    return diskcache.cached(path, "worksets_default", MODULES, lambda: _hidden_by_default(path))


def view_hidden(path, view_id):
    """The workset ids a view hides, or None when the file is not workshared."""
    ids = table.table(path)
    if len(ids) < 2:
        return None
    vs = views(path)
    hide, named, template = vs.get(view_id, (frozenset(), frozenset(), None))
    if not named and template in vs:
        hide, named, _template = vs[template]
    hide = hide | (hidden_by_default(path) - named)
    return frozenset(ids[g] for g in hide if g in ids)


def source_worksets(path):
    """{element id: workset id} of a model's elements (empty when it is not workshared)."""
    return table.elements(path)


def visible(items, hidden):
    """The linkgeom Items (or Footprints) a view hiding the worksets `hidden` shows."""
    if not hidden:
        return items
    return [i for i in items if i.workset not in hidden]
