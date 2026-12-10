"""Unit tests for an annotation family's elements shown or hidden by its instance's values."""
from types import SimpleNamespace as NS

from rvt_prt.elements import families

ID = lambda i: {"m_id": {"m_id64": i}}


class Recs:
    """Just what families.visibility reads: record classes and decoded graphs."""

    def __init__(self, records):
        self.records = records  # {id: (class, [(object name, fields)])}

    def cls(self, i):
        return self.records.get(i, (None,))[0]

    def of(self, classes, ids):
        return sorted(i for i in ids if self.cls(i) in classes)

    def graph(self, i):
        if i not in self.records:
            return None
        return NS(objects=[NS(name=n, fields=f) for n, f in self.records[i][1]])


def curve(flags, *extra):
    return ("CurveElem", [("CurveElem", {"m_famElemVisibility": {"m_flags": flags}}), *extra])


def driven_by(param):
    return ("FamilyParametrizedElemParamsCell",
            {"m_paramDrivenData": [{"m_elemPropId": ID(families.IS_VISIBLE), "m_famParamId": ID(param)}]})


def in_sketch(sketch):
    return ("SketchMembership", {"m_groupId": ID(sketch)})


RECORDS = {
    1: curve(57406),                                      # a line: shown
    2: curve(57406, driven_by(90)),                       # shown when "Box" is
    3: curve(-1),                                         # a reference line: never
    4: curve(-1, in_sketch(20)),                          # a region's boundary: as the region
    5: curve(57406, in_sketch(21)),                       # a line in a sketch nothing uses: shown
    6: curve(-1, in_sketch(21)),                          # a stray sketch's line: never
    10: ("FilledRegion", [("FilledRegion", {}), driven_by(91)]),
    20: ("VarSketch", [("VarSketch", {"m_userId": ID(10)})]),
    21: ("VarSketch", [("VarSketch", {})]),
    90: ("ParamElemFamily", [("ParamDefYesNo", {"m_caption": "Box"})]),
    91: ("ParamElemFamily", [("ParamDefYesNo", {"m_caption": "Circle"})]),
}


def shown(values):
    recs = Recs(RECORDS)
    vis = families.visibility(recs, NS(members=set(RECORDS)))
    return {i for i in (1, 2, 3, 4, 5, 6) if families._shown(vis, values, i)}


def test_parameters_show_and_hide_their_elements():
    assert shown({"Box": 1, "Circle": 0}) == {1, 2, 5}
    assert shown({"Box": 0, "Circle": 1}) == {1, 4, 5}


def test_an_element_keeps_its_own_setting_without_a_value_for_its_parameter():
    assert shown({}) == {1, 2, 4, 5}


def test_a_label_shows_its_parameters_text():
    recs = Recs({90: ("ParamElemFamily", [("ParamDefString", {"m_caption": "Ref"})])})
    t = families.FamilyText((0, 0, 0), (0, 1, 0), (1, 0, 0), [("REF", False, False, 0, 0, None)], 9, "Arial", 0,
                            None, param=90)
    assert families._labelled(recs, t, {"Ref": "C12"}).lines[0][0] == "C12"
    assert families._labelled(recs, t, {}).lines[0][0] == "REF"


def test_a_title_blocks_nested_families_show_as_its_values_say(monkeypatch):
    import numpy as np
    shift = lambda x: np.array([[1, 0, 0, x], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1.0]])
    docs = {1: NS(members={10, 11}), 2: NS(members=set()), 3: NS(members=set())}
    recs = NS(of=lambda classes, ids: sorted(ids), fields=lambda i: {"m_categoryId": i})
    monkeypatch.setattr(families, "instance_transforms", lambda path: {10: shift(1.0), 11: shift(2.0)})
    monkeypatch.setattr(families, "instance_family", lambda recs, i: {10: 2, 11: 3}[i])
    monkeypatch.setattr(families, "visibility", lambda recs, d: {})
    monkeypatch.setattr(families, "instance_values", lambda recs, i: {})
    monkeypatch.setattr(families, "family_texts", lambda path, fam: [])
    monkeypatch.setattr(families, "_visible_curves", lambda path, docs, recs, fam, vis, values: [[(0, 0, 0), (1, 0, 0)]])
    monkeypatch.setattr(families, "element_id", lambda v: v)
    monkeypatch.setattr(families, "evaluated", lambda recs, d, values: values)
    monkeypatch.setattr(families, "associated", lambda recs, i, values: {})
    vis = {10: ("Key Plan", False), 11: ("North Arrow", False)}
    out = families._nested("model.rvt", docs, recs, 99, shift(10.0), 1, vis, {"Key Plan": 1}, {})
    assert [(owner, m[0, 3], category) for owner, m, _c, _t, category in out] == [(99, 11.0, 2)]


def test_formulas_choose_a_key_plans_tile():
    # "if(and(Drawing Number = 13, or(Package Number = 7, Package Number = 8)), 1, 2) < 2"
    num, param = (lambda v: ("num", v)), (lambda c: ("param", c))
    tile = ("cmp", 8, ("fn", "if", [("fn", "and", [("cmp", 6, param("Drawing Number"), num(13.0)),
                                                   ("fn", "or", [("cmp", 6, param("Package Number"), num(7.0)),
                                                                 ("cmp", 6, param("Package Number"), num(8.0))])]),
                                    num(1.0), num(2.0)]), num(2.0))
    assert families._evaluate(tile, {"Drawing Number": 13, "Package Number": 8}) == 1
    assert families._evaluate(tile, {"Drawing Number": 12, "Package Number": 8}) == 0
    assert families._evaluate(tile, {"Drawing Number": 13, "Package Number": 3}) == 0


def test_a_formula_needing_an_unknown_value_keeps_the_stored_one(monkeypatch):
    monkeypatch.setattr(families, "formulas", lambda recs, d: {"Shown": ("cmp", 6, ("param", "Missing"), ("num", 1.0))})
    assert families.evaluated(None, None, {"Shown": 1})["Shown"] == 1


def test_visible_curves_keep_their_line_style(monkeypatch):
    monkeypatch.setattr(families, "instance_transforms", lambda path: {})
    doc = NS(curves=[families.Curve(1, [(0, 0, 0), (1, 0, 0)], style=55), families.Curve(2, [(0, 0, 0), (0, 1, 0)])],
             members=set())
    recs = NS(of=lambda classes, ids: [])
    out = families._visible_curves("model.rvt", {7: doc}, recs, 7, {2: ("Box", False)}, {})
    assert [(list(c), c.style) for c in out] == [([(0, 0, 0), (1, 0, 0)], 55)]
