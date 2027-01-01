"""View filters (ParameterFilterElement) and the filters a view hides, from the records'
object graphs (channel 102).

- ParameterFilterElement: m_name; m_oCategoryRule -> FilterCategoryRule.m_categories; its rules
  are the FilterStringRule objects of its graph (m_ruleString; m_oValueProvider ->
  ParameterValueProvider.m_parameter, a BuiltInParameter such as -1140325
  RBS_SYSTEM_CLASSIFICATION_PARAM; m_oEvaluator, whose class is the test: FilterStringContains,
  BeginsWith, EndsWith, Equals).
- A view lists its filters in FilterOverrides.m_oaSettings -> FilterGraphicSettings
  (m_filterElemId, m_bVisibilityFlag, m_bEnabledFlag). Snowdon's HVAC views hide Domestic,
  Sanitary and Vent: those piping systems are not printed, linked or not.
- The graphics a shown filter gives: FilterGraphicSettings.m_pOverrideGraphicSettings ->
  OverrideGraphicSettings, m_bHalftone and an object per override set: m_oProjPenColor
  (m_color, 0x00BBGGRR, 0x1000000 none), the surface's foreground pattern m_oProjFillPattern
  (m_fillPatternId) and m_oProjFillColor, and its background's m_oSurfaceBackgroundPatternId-
  Overrider and m_oSurfaceBackgroundPatternColorOverrider. The first filter of the view's list
  that sets one has it.
An element matches a filter when its category is one of the filter's and its parameter value
satisfies the rule; the value of the system classification is taken from its system type's name,
the others from its own and its type's records (values): the type's name (SymbolInfo.m_name), its
family's (Family.m_name), and any text parameter (ParamValueSetAString.m_paramSet), such as the
type's mark (-1001405) or comments (-1010105). An MEP model's 60 filters test the type's name in
142 of their rules.
"""
import functools
from dataclasses import dataclass, field

SYSTEM_CLASSIFICATION = -1140325  # BuiltInParameter RBS_SYSTEM_CLASSIFICATION_PARAM
TYPE_NAME, FAMILY_NAME = -1002001, -1002002  # BuiltInParameter SYMBOL_NAME_PARAM, SYMBOL_FAMILY_NAME_PARAM
OPS = {"FilterStringContains": lambda v, s: s.lower() in v.lower(),
       "FilterStringBeginsWith": lambda v, s: v.lower().startswith(s.lower()),
       "FilterStringEndsWith": lambda v, s: v.lower().endswith(s.lower()),
       "FilterStringEquals": lambda v, s: v.lower() == s.lower()}


@dataclass
class Filter:
    element_id: int
    name: str
    categories: frozenset
    rules: list = field(default_factory=list)  # [(parameter id, operator class name, string)], every string rule
    tree: tuple | None = None  # ("and" | "or", inverted, [nodes]); ("not", node); ("rule", param, op, value)

    def matches(self, category, classification, values=None):
        """True when an element of `category` whose system classification is `classification`
        (and whose other parameters are `values`, {parameter id: value}, where given) passes the
        filter's rules (a filter without rules matches every element of its categories). A rule
        on a parameter not evaluated here is unknown, and a filter whose result is unknown does
        not match: no match rather than a guess."""
        if category not in self.categories:
            return False
        if self.tree is None:
            return True
        return _evaluate(self.tree, {**(values or {}), SYSTEM_CLASSIFICATION: classification}) is True


def _evaluate(node, values):
    """True, False or None (unknown) for a rule tree, given {parameter id: string value}."""
    kind = node[0]
    if kind == "rule":
        _k, param, op, value = node
        if not isinstance(values.get(param), str) or op not in OPS:
            return None
        return OPS[op](values[param], value)
    if kind == "not":
        r = _evaluate(node[1], values)
        return None if r is None else not r
    _k, inverted, children = node
    results = [_evaluate(c, values) for c in children]
    if kind == "and":
        r = False if False in results else (None if None in results else True)
    else:
        r = True if True in results else (None if None in results else False)
    return r if r is None or not inverted else not r


def _node(g, i):
    """The rule tree of object i of a ParameterFilterElement's graph."""
    o = g.objects[i]
    f = o.fields
    targets = lambda key: [t for p in (f.get(key) or []) if (t := g.target(i, p)) is not None]
    if o.name in ("LogicalAndFilterData", "LogicalOrFilterData"):
        return ("and" if "And" in o.name else "or", bool(f.get("m_inverted")), [_node(g, t) for t in targets("m_filters")])
    if o.name == "ElementParameterFilterData":
        return ("and", bool(f.get("m_inverted")), [_node(g, t) for t in targets("m_rules")])
    if o.name == "FilterInverseRule":
        inner = g.target(i, f.get("m_oInnerRule"))
        return ("not", _node(g, inner)) if inner is not None else ("rule", None, "?", None)
    provider, evaluator = g.target(i, f.get("m_oValueProvider")), g.target(i, f.get("m_oEvaluator"))
    param = g.objects[provider].fields.get("m_parameter") if provider is not None else None
    param = param["m_id"]["m_id64"] if isinstance(param, dict) else None
    value = f.get("m_ruleString", f.get("m_ruleValue"))
    return ("rule", param, g.objects[evaluator].name if evaluator is not None else "?", value)


def _filter(eid, g):
    f = g.objects[0].fields
    cats = next((frozenset(c["m_id"]["m_id64"] for c in o.fields.get("m_categories", []))
                 for o in g.objects if o.name == "FilterCategoryRule"), frozenset())
    combination = g.target(0, f.get("m_oRuleCombination"))
    tree = _node(g, combination) if combination is not None else None
    rules = []

    def collect(n):
        if n[0] == "rule":
            rules.append(n[1:])
        elif n[0] == "not":
            collect(n[1])
        else:
            for c in n[2]:
                collect(c)
    if tree is not None:
        collect(tree)
    if tree is not None and not rules:
        tree = None
    return Filter(eid, f.get("m_name", ""), cats, rules, tree)


MODULES = ("filters", "objgraph", "registry", "gelements")


def _texts(g, params):
    """{parameter id: text} of a record's own text parameters among `params`."""
    out = {}
    for o in g.objects:
        if o.name == "ParamValueSetAString":
            for e in o.fields.get("m_paramSet") or []:
                p = e["m_paramId"]["m_id"]["m_id64"]
                if p in params and isinstance(e.get("m_value"), str):
                    out[p] = e["m_value"]
    return out


def texts(path, params, element_ids):
    """{element id: {parameter id: text}} of the elements of a type among `element_ids`: their
    type's name, its family's name and the text parameters of `params`, their own and the type's."""
    from ..core import objgraph
    bodies = objgraph.channel_bodies(path, 102)
    dec = objgraph.decoder(path)
    families, types, shared, out = {}, {}, {}, {}

    def family(fid):
        if fid not in families:
            families[fid] = objgraph.root(path, bodies[fid]).get("m_name") if fid in bodies else None
        return families[fid]

    def typed(tid):
        if tid not in types:
            got = {}
            g = dec.graph(bodies[tid]) if tid in bodies else None
            if g is not None:
                got = _texts(g, params)
                name = next((o.fields.get("m_name") for o in g.objects if o.name == "SymbolInfo"), None)
                if TYPE_NAME in params and isinstance(name, str):
                    got[TYPE_NAME] = name
                name = family(objgraph.ref(g.objects[0].fields.get("m_familyId"))) if FAMILY_NAME in params else None
                if isinstance(name, str):
                    got[FAMILY_NAME] = name
            types[tid] = got
        return types[tid]

    for eid in element_ids:
        if eid not in bodies:
            continue
        g = dec.graph(bodies[eid])
        if g is None:
            continue
        f = g.objects[0].fields
        tid = objgraph.ref(f.get("m_idType")) or objgraph.ref(f.get("m_masterSymbolId"))
        if tid is None:
            continue  # a type, or an element of no type
        got = {**typed(tid), **_texts(g, params)}
        if got:  # one dict for all with the same: thousands of trays are of a few types
            out[eid] = shared.setdefault(tuple(sorted(got.items())), got)
    return out


def _values(path, params, categories):
    from ..elements import gelements
    return texts(path, params, [e for e, category in gelements.categories(path).items() if category in categories])


def _tested(filters_, known=lambda p: True):
    """(parameters, categories) of the filters' rules on text: what of an element they test."""
    params = frozenset(p for f in filters_ for p, _op, _v in f.rules if p is not None and p != SYSTEM_CLASSIFICATION and known(p))
    return params, frozenset(c for f in filters_ if any(r[0] in params for r in f.rules) for c in f.categories)


def symbol_values(rf, path, symbols):
    """values() of annotation and detail symbols, [(instance id, category)]: gelements, where
    values finds its elements, has no head of theirs."""
    params, categories = _tested(read(rf, path).values())
    return texts(path, params, [i for i, category in symbols if i is not None and category in categories]) if params else {}


def values(rf, path, source=None):
    """{element id: {parameter id: text}} of the elements of `source` (the model itself, or the
    file of one of its links) that the model's filters may test. A parameter of the project (its
    id positive) is its own file's: a link's elements have the built-in ones only."""
    every = read(rf, path).values()
    linked = source is not None and str(source) != str(path)
    params, categories = _tested(every, lambda p: not (linked and p > 0))
    if not params or not categories:
        return {}
    import hashlib
    from ..core import diskcache
    source = str(path if source is None else source)
    tag = hashlib.sha1(repr((sorted(params), sorted(categories))).encode()).hexdigest()[:8]  # a link's, by host
    return diskcache.cached(source, f"filter_values_{tag}", MODULES, lambda: _values(source, params, categories))


def _disk(name, fn):
    @functools.cache
    def wrapper(rf, path):
        from ..core import diskcache
        return diskcache.cached(path, name, MODULES, lambda: fn(rf, path))
    wrapper.__doc__ = fn.__doc__
    return wrapper


def _read(rf, path):
    """{filter id: Filter}."""
    from ..core import objgraph
    return {eid: _filter(eid, g) for eid, g in objgraph.elements(path, ("ParameterFilterElement",))}


read = _disk("filters", _read)


def _all_hidden_in_view(rf, path):
    from ..core import objgraph
    fs = read(rf, path)
    out = {}
    for eid, g in objgraph.elements(path, ("DBView*",)):
        res = []
        for o in g.objects:
            if o.name == "FilterGraphicSettings":
                fid = objgraph.ref(o.fields.get("m_filterElemId"))
                if fid in fs and not o.fields.get("m_bVisibilityFlag") and o.fields.get("m_bEnabledFlag") and fs[fid] not in res:
                    res.append(fs[fid])
        if res:
            out[eid] = res
    return out


all_hidden_in_view = _disk("hidden_filters", _all_hidden_in_view)


def hidden_in_view(rf, path, view_id):
    """The filters a view (or template) hides: its entries with visible = 0."""
    if view_id is None:
        return []
    return all_hidden_in_view(rf, path).get(view_id, [])


def hidden(filters, category, classification):
    """True when any of the (hidden) filters matches the element."""
    return any(f.matches(category, classification) for f in filters)


NO_COLOUR = 0x1000000


@dataclass(frozen=True)
class Look:
    """What a view's filters change in how an element is drawn; None as without them."""
    line: tuple | None = None  # its projection lines' rgb
    fill: tuple | None = None  # the rgb of its surfaces' solid fill
    halftone: bool = False
    clear: float | None = None  # the transparency of its surfaces, 0 to 1
    pen: int | None = None  # its projection lines' pen number
    pattern: int | None = None  # ... and line pattern, a LinePatternElem


def _rgb(value):
    if not isinstance(value, int) or not 0 <= value < NO_COLOUR:
        return None
    return tuple((value >> s & 255) / 255 for s in (0, 8, 16))


def _look(g, i, solid):
    """The Look of the OverrideGraphicSettings object `i`; `solid` the ids of the solid patterns."""
    from ..core import objgraph
    f = g.objects[i].fields

    def of(key, name):
        j = g.target(i, f.get(key))
        return g.objects[j].fields.get(name) if j is not None else None
    fill = None
    for pattern, colour, shown in (("m_oProjFillPattern", "m_oProjFillColor", "m_bProjFillPatternVisible"),
                                   ("m_oSurfaceBackgroundPatternIdOverrider", "m_oSurfaceBackgroundPatternColorOverrider",
                                    "m_bSurfaceBackgroundFillPatternVisible")):  # the foreground covers the background
        pid = of(pattern, "m_fillPatternId")
        if fill is None and f.get(shown, True) and pid is not None and pid["m_id"]["m_id64"] in solid:
            fill = _rgb(of(colour, "m_color"))
    pen = of("m_oProjPenNumber", "m_penNumber")
    return Look(_rgb(of("m_oProjPenColor", "m_color")), fill, bool(f.get("m_bHalftone")),
                (of("m_oSurfacesTransparency", "m_transparency") or 0) / 100 or None,
                pen if pen is not None and pen > 0 else None, objgraph.ref(of("m_oProjLinePattern", "m_linePatternId")))


def _all_looks(rf, path):
    from ..core import objgraph
    fs = read(rf, path)
    solid = {eid for eid, g in objgraph.elements(path, ("FillPatternElem",))
             if any(o.name == "FillPattern" and not o.fields.get("m_gridsArr") for o in g.objects)}
    out = {}
    for eid, g in objgraph.elements(path, ("DBView*",)):
        res = []
        for i, o in enumerate(g.objects):
            if o.name != "FilterGraphicSettings" or not o.fields.get("m_bVisibilityFlag") or not o.fields.get("m_bEnabledFlag"):
                continue
            fid, j = objgraph.ref(o.fields.get("m_filterElemId")), g.target(i, o.fields.get("m_pOverrideGraphicSettings"))
            if fid in fs and j is not None and (look := _look(g, j, solid)) != Look():
                res.append((fs[fid], look))
        if res:
            out[eid] = res
    return out


all_looks = _disk("filter_looks", _all_looks)


def looks_in_view(rf, path, view_id, template_id=None):
    """[(Filter, Look)] of the filters a view shows and draws otherwise, in its order; its
    template's where it has none."""
    every = all_looks(rf, path)
    return every.get(view_id) or every.get(template_id) or []


def look(looks, category, classification, values=None):
    """The Look of an element: each part the first matching filter's that sets it; None if none does."""
    got = [k for f, k in looks if f.matches(category, classification, values)]
    if not got:
        return None
    return Look(next((k.line for k in got if k.line), None), next((k.fill for k in got if k.fill), None), any(k.halftone for k in got),
                next((k.clear for k in got if k.clear), None), next((k.pen for k in got if k.pen), None),
                next((k.pattern for k in got if k.pattern), None))
