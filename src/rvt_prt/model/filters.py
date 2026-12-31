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


def _values(path, params, categories):
    from ..core import objgraph
    from ..elements import gelements
    of = gelements.categories(path)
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

    for eid, category in of.items():
        if category not in categories or eid not in bodies:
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


def values(rf, path, source=None):
    """{element id: {parameter id: text}} of the elements of `source` (the model itself, or the
    file of one of its links) that the model's filters may test. A parameter of the project (its
    id positive) is its own file's: a link's elements have the built-in ones only."""
    every = read(rf, path).values()
    linked = source is not None and str(source) != str(path)
    params = frozenset(p for f in every for p, _op, _v in f.rules if p is not None and p != SYSTEM_CLASSIFICATION
                       and not (linked and p > 0))
    categories = frozenset(c for f in every if any(r[0] in params for r in f.rules) for c in f.categories)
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
