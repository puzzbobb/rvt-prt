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
