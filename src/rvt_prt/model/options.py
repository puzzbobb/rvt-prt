"""Design options: which elements a view shows, by the design option they belong to.

Read from the records' object graphs (channel 102):
- DesignOptionSet.m_mainDesignOption: the set's primary option.
- DesignOption.m_DesignOptionSetId: the set an option belongs to.
- An element's `m_designOptionId` (-1 for none: the main model), a field of every element
  record's root object.
- A view's choices: its DesignOptionViewSettings object (DBView.m_oDesignOptionViewSettings),
  `m_mOverridingOptions2` [{first: set id, second: option id}]; a set it does not name shows its
  primary option ("Automatic"). Its template's choices where the view has none.

A view shows the main model and of each set its primary option, or the option it chooses in
its place; every other option's elements are left out. A link shows its own primary options. A 156 MB MEP model keeps equipment and ductwork superseded or
held back in secondary options ("Hidden Elements", "... (superseded)") that its plans drew over
Revit's: none of its views chooses them, and Revit's prints leave them out. Views choosing an
option were seen in that model (one) and Snowdon Architectural 2024 (twelve); Snowdon HVAC and
the 39-sheet MEP model have none.
"""
import functools

from ..core import diskcache, objgraph

MODULES = ("options", "objgraph", "registry")


def _project(path):
    """({option id: set id}, {set id: primary option id}, {view id: ((set, option) ..., template)})."""
    sets, mains, views = {}, {}, {}
    for eid, g in objgraph.elements(path, ("DesignOptionSet", "DesignOption", "DBView*")):
        name, f = g.objects[0].name, g.objects[0].fields
        if name == "DesignOptionSet":
            main = objgraph.ref(f.get("m_mainDesignOption"))
            if main is not None:
                mains[eid] = main
        elif name == "DesignOption":
            s = objgraph.ref(f.get("m_DesignOptionSetId"))
            if s is not None:
                sets[eid] = s
        else:
            chosen = []
            for o in g.objects:
                if o.name == "DesignOptionViewSettings":
                    for e in o.fields.get("m_mOverridingOptions2", []) or []:
                        if isinstance(e, dict):
                            s, opt = objgraph.ref(e.get("first")), objgraph.ref(e.get("second"))
                            if s is not None and opt is not None:
                                chosen.append((s, opt))
                    break
            views[eid] = (tuple(chosen), objgraph.ref(f.get("m_viewTemplateId")))
    return sets, mains, views


@functools.cache
def project(path):
    return diskcache.cached(path, "options_project", MODULES, lambda: _project(path))


def _elements(path):
    """{element id: design option id} of every element in a design option, from its record's
    root object alone."""
    out = {}
    for eid, body in objgraph.channel_bodies(path, 102).items():
        fields = objgraph.root(path, body) if len(body) >= 2 else None
        if fields is None:
            continue
        opt = objgraph.ref(fields.get("m_designOptionId"))
        if opt is not None:
            out[eid] = opt
    return out


@functools.cache
def elements(path):
    return diskcache.cached(path, "options_elements", MODULES, lambda: _elements(path))


def view_shows(path, view_id):
    """The options a view shows: each set's primary option, or the one the view (else its
    template) chooses in its place. None when the model has no options."""
    sets, mains, views = project(path)
    if not sets:
        return None
    chosen, template = views.get(view_id, ((), None))
    if not chosen and template is not None:
        chosen = views.get(template, ((), None))[0]
    out = dict(mains)
    out.update((s, opt) for s, opt in chosen if sets.get(opt) == s)
    return frozenset(out.values())


def source_options(path):
    """{element id: option id} of a model's elements in a design option."""
    return elements(path) if project(path)[0] else {}


def shown(option, shows):
    """Whether a view showing the options `shows` (view_shows) shows an element of `option`."""
    return option is None or shows is None or option in shows


def visible(items, shows):
    """The linkgeom Items (or Footprints) a view showing the options `shows` shows."""
    if shows is None:
        return items
    return [i for i in items if shown(i.option, shows)]
