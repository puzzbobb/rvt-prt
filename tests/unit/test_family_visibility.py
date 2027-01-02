"""Unit tests for an annotation family's elements shown or hidden by its instance's values."""
from types import SimpleNamespace as NS

import numpy as np

from rvt_prt.elements import families

ID = lambda i: {"m_id": {"m_id64": i}}


class Recs:
    """Just what families.visibility reads: record classes and decoded graphs."""

    def __init__(self, records):
        self.records = records  # {id: (class, [(object name, fields)])}
        self.params = {}  # families._params' (Records.params)

    def cls(self, i):
        return self.records.get(i, (None,))[0]

    def of(self, classes, ids):
        return sorted(i for i in ids if self.cls(i) in classes)

    def fields(self, i):
        g = self.graph(i)
        return g.objects[0].fields if g is not None else {}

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
    recs = NS(of=lambda classes, ids: sorted(ids), fields=lambda i: {"m_categoryId": i}, graph=lambda i: None)
    monkeypatch.setattr(families, "instance_transforms", lambda path: {10: shift(1.0), 11: shift(2.0)})
    monkeypatch.setattr(families, "instance_family", lambda recs, i: {10: 2, 11: 3}[i])
    monkeypatch.setattr(families, "visibility", lambda recs, d: {})
    monkeypatch.setattr(families, "instance_values", lambda recs, i, symbol=None: {})
    monkeypatch.setattr(families, "family_texts", lambda path, fam: [])
    monkeypatch.setattr(families, "_visible_curves", lambda path, docs, recs, fam, vis, values, vis_of=None: [[(0, 0, 0), (1, 0, 0)]])
    monkeypatch.setattr(families, "element_id", lambda v: v)
    monkeypatch.setattr(families, "evaluated", lambda recs, d, values: values)
    monkeypatch.setattr(families, "associated", lambda recs, i, values, symbol=None: {})
    vis = {10: ("Key Plan", False), 11: ("North Arrow", False)}
    out = families._nested("model.rvt", docs, recs, 99, shift(10.0), 1, vis, {"Key Plan": 1}, {})
    assert [(owner, m[0, 3], category) for owner, m, _c, _t, category, _i in out] == [(99, 11.0, 2)]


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
    monkeypatch.setattr(families, "_sized", lambda recs, d, values: None)
    monkeypatch.setattr(families, "instance_transforms", lambda path: {})
    doc = NS(fills=[], curves=[families.Curve(1, [(0, 0, 0), (1, 0, 0)], style=55), families.Curve(2, [(0, 0, 0), (0, 1, 0)])],
             members=set())
    recs = NS(of=lambda classes, ids: [])
    out = families._visible_curves("model.rvt", {7: doc}, recs, 7, {2: ("Box", False)}, {})
    assert [(list(c), c.style) for c in out] == [([(0, 0, 0), (1, 0, 0)], 55)]


def test_a_nested_familys_hidden_lines_stay_hidden(monkeypatch):
    monkeypatch.setattr(families, "_sized", lambda recs, d, values: None)
    # a breaker symbol nesting a masking region family whose reference lines are never shown
    import numpy as np
    shift = np.array([[1, 0, 0, 5.0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1.0]])
    host = NS(fills=[], curves=[families.Curve(1, [(0, 0, 0), (1, 0, 0)])], members={10})
    mask = NS(fills=[], curves=[families.Curve(2, [(0, 0, 0), (0, 1, 0)], style=55), families.Curve(3, [(0, 0, 0), (9, 0, 0)])],
              members=set())
    monkeypatch.setattr(families, "instance_transforms", lambda path: {10: shift})
    monkeypatch.setattr(families, "instance_family", lambda recs, i: 8)
    monkeypatch.setattr(families, "visibility", lambda recs, d: {3: (None, False)} if d is mask else {})
    monkeypatch.setattr(families, "instance_values", lambda recs, i, symbol=None: {})
    monkeypatch.setattr(families, "associated", lambda recs, i, values, symbol=None: {})
    monkeypatch.setattr(families, "evaluated", lambda recs, d, values: values)
    recs = NS(of=lambda classes, ids: [] if "FilledRegion" in classes else sorted(ids), graph=lambda i: None)
    out = families._visible_curves("model.rvt", {7: host, 8: mask}, recs, 7, {}, {})
    assert [([tuple(map(float, p)) for p in c], c.style) for c in out] == [
        ([(0.0, 0.0, 0.0), (1.0, 0.0, 0.0)], None), ([(5.0, 0.0, 0.0), (5.0, 1.0, 0.0)], 55)]


def test_a_nested_line_based_family_is_not_drawn_at_its_saved_length(monkeypatch):
    monkeypatch.setattr(families, "_sized", lambda recs, d, values: None)
    # a schematic pipe run nesting a line family placed along it (10), and a plain symbol (11):
    # the line's 9 ft saved length is not its host's, so only the symbol is drawn from its document
    import numpy as np
    host = NS(fills=[], curves=[], members={10, 11})
    line = NS(fills=[], curves=[families.Curve(2, [(0, 0, 0), (9, 0, 0)])], members=set())
    symbol = NS(fills=[], curves=[families.Curve(3, [(0, 0, 0), (0, 1, 0)])], members=set())
    monkeypatch.setattr(families, "instance_transforms", lambda path: {10: np.eye(4), 11: np.eye(4)})
    monkeypatch.setattr(families, "instance_family", lambda recs, i: {10: 8, 11: 9}[i])
    monkeypatch.setattr(families, "visibility", lambda recs, d: {})
    monkeypatch.setattr(families, "instance_values", lambda recs, i, symbol=None: {})
    monkeypatch.setattr(families, "associated", lambda recs, i, values, symbol=None: {})
    monkeypatch.setattr(families, "evaluated", lambda recs, d, values: values)
    graphs = {10: NS(objects=[NS(name="FamilyInstance", fields={}), NS(name="CurveBasedFamInstCurveDriver", fields={})]),
              11: NS(objects=[NS(name="FamilyInstance", fields={})])}
    recs = NS(of=lambda classes, ids: sorted(ids), graph=graphs.get)
    out = families._visible_curves("model.rvt", {7: host, 8: line, 9: symbol}, recs, 7, {}, {})
    assert [[tuple(map(float, p)) for p in c] for c in out] == [[(0.0, 0.0, 0.0), (0.0, 1.0, 0.0)]]


def test_invisible_lines_are_not_kept(monkeypatch):
    monkeypatch.setattr(families, "curve", lambda i, g: families.Curve(i, [(0, 0, 0), (1, 0, 0)], style={1: 55, 2: 66}[i]))
    recs = NS(of=lambda classes, ids: [] if "FilledRegion" in classes else sorted(ids), graph=lambda i: None)
    d = NS(members={1, 2}, curves=[], fills=[])
    families._build(recs, d, {66})
    assert [c.element_id for c in d.curves] == [1]


def test_a_hosts_type_parameter_chooses_a_nested_instances_type():
    # the host's "Symbol" names, through a NestedFamSymRefElem, the type its nested symbol takes
    p = lambda cap: ("ParamElemFamily", [("ParamDefYesNo", {"m_caption": cap})])
    recs = Recs({
        1: ("FamilyInstance", [("FamilyInstance", {}), ("InstanceInfo", {"m_symbolId": ID(30)}),
                               ("FamilyParametrizedElemParamsCell", {"m_paramDrivenData": [
                                   {"m_elemPropId": ID(-1), "m_famParamId": ID(90), "m_bIsSymbol": True}]})]),
        20: ("NestedFamSymRefElem", [("NestedFamSymRefElem", {"m_foreignElemRef": {"m_id64": 31}})]),
        30: ("FamilySymbol", [("FamilySymbol", {"m_familyId": ID(5)}),
                              ("FamilyParams", {"m_params": [{"m_paramId": ID(91), "m_int": 0}]})]),
        31: ("FamilySymbol", [("FamilySymbol", {"m_familyId": ID(5)}),
                              ("FamilyParams", {"m_params": [{"m_paramId": ID(91), "m_int": 1}]})]),
        40: ("FamilySymbol", [("FamilySymbol", {}),
                              ("FamilyParams", {"m_params": [{"m_paramId": ID(90), "m_elemId": ID(20)}]})]),
        90: p("Symbol"),
        91: p("Rectangle"),
    })
    recs.fields = lambda i: recs.graph(i).objects[0].fields
    host = {"Symbol": families.instance_values(recs, 40, 40)["Symbol"]}
    assert host["Symbol"] == 31
    assert families.nested_values(recs, 1, host) == (5, {"Rectangle": 1})
    assert families.nested_values(recs, 1, {}) == (5, {"Rectangle": 0})


def test_a_symbols_own_curves_leave_out_what_revit_hides(monkeypatch):
    from rvt_prt.elements import savedgraphics as sg
    E = lambda style, flags: NS(name="Edge", fields={"m_GInfo": {"m_categoryId": {"m_id": {"m_id64": style}}, "m_flags": flags}})
    region = lambda flags: NS(name="Geometry", fields={"m_GInfo": {"m_flags": flags}})
    # objects: 0 a shown region, 1 a hidden one, 2-3 edges in a printed style (one with its own 0x20), 4 an invisible-lines edge
    g = NS(objects=[region(0x8C004), region(0x8C0E4), E(7, 0x88204), E(7, 0x88224), E(9, 0x88204)])
    line = lambda *a, **k: sg.Prim((), "curve", [np.array([(0, 0, 0), (1, 0, 0)])], *a, **k)
    prims = [line(7, gflags=0x1088004),                                  # drawn
             line(7, gflags=0x10880E4),                                  # hidden by its parameter
             line(-1, gflags=0x1088004, silhouette=True),                # a side view's outline
             sg.Prim((("dir", 0, False, (1.0, 0.0, 0.0), None),), "curve", [np.zeros((2, 3))], 7),  # seen from the side only
             sg.Prim((), "solid", [], -1, solid=(5, 0, np.eye(4))),
             sg.Prim((), "solid", [], -1, solid=(5, 1, np.eye(4))),
             sg.Prim((), "solid", [], -1, solid=(5, 0, np.eye(4)), hidden=True)]  # in a hidden group
    link = NS(graph=lambda sym: g, primitives=lambda sym: prims)
    edges = {0: [(2, np.zeros((2, 3))), (3, np.ones((2, 3))), (4, np.ones((2, 3)))], 1: [(2, np.zeros((2, 3)))]}
    monkeypatch.setattr(sg, "_edge_walk", lambda g, gi: edges[gi])
    out = sg.own_curves(link, 5, {7: -2000150, 9: -2000064})
    assert [style for _pts, style in out] == [7, 7, 7]


def test_a_mirrored_variants_saved_curves_are_drawn_as_stored(monkeypatch):
    from rvt_prt.elements import savedgraphics as sg
    recs = Recs({1: ("FamilyInstance", [("FamilyInstance", {}), ("InstanceInfo", {"m_symbolId": ID(2)})]),
                 2: ("FamilySymbol", [("FamilySymbol", {"m_mirrored": True})])})
    recs.fields = lambda i: recs.graph(i).objects[0].fields
    monkeypatch.setattr(families, "_saved", lambda path: (None, {}))
    monkeypatch.setattr(sg, "own_curves", lambda link, sym, styles: [(np.array([(0, 2.0, 0), (1, 3.0, 0)]), 7)])
    out = families._saved_own("model.rvt", recs, 1)
    assert [list(c) for c in out] == [[(0.0, -2.0, 0.0), (1.0, -3.0, 0.0)]] and out[0].style == 7


def test_a_solid_region_fills_in_its_types_colour_and_keeps_its_hole(monkeypatch):
    # a FilledRegion of the file's solid fill (68 here), its type's category styled red, its sketch two
    # squares, one inside the other; and a masking region, white
    sq = lambda a, b: [[(a, a, 0), (b, a, 0)], [(b, a, 0), (b, b, 0)], [(b, b, 0), (a, b, 0)], [(a, b, 0), (a, a, 0)]]
    edges = {100 + k: (5, seg) for k, seg in enumerate(sq(0, 4) + sq(1, 2))}
    edges.update({200 + k: (6, seg) for k, seg in enumerate(sq(7, 8))})
    graphs = {i: NS(objects=[NS(name="SketchMembership", fields={"m_groupId": ID(sk)})]) for i, (sk, _s) in edges.items()}
    fields = {1: {"m_sketchId": ID(5), "m_attrId": ID(9)}, 2: {"m_sketchId": ID(6), "m_bMasking": True},
              9: {"m_fillPatternElemId": ID(68), "m_lineAndTextAttr": {"m_categoryId": ID(11)}},
              11: {"m_gstyleIds": [ID(12)]}}
    graphs[12] = NS(objects=[NS(name="GStyle", fields={"m_color": 0x0000FF})])
    monkeypatch.setattr(families, "curve", lambda i, g: families.Curve(i, edges[i][1]))
    recs = NS(of=lambda classes, ids: [1, 2] if "FilledRegion" in classes else sorted(edges),
              graph=graphs.get, fields=lambda i: fields.get(i, {}))
    out = {rid: (rings, colour) for rid, rings, colour in families._fills(recs, NS(members=set()), {68})}
    assert [rid for rid, *_r in families._fills(recs, NS(members=set()), {20})] == [2]  # a pattern of lines there: the mask alone
    assert out[1][1] == (1.0, 0.0, 0.0) and out[2][1] == (1.0, 1.0, 1.0)
    assert sorted(len(set(r)) for r in out[1][0]) == [4, 4]  # the outer square and its hole, once each


def test_a_line_based_symbols_mask_is_as_long_as_its_line(monkeypatch):
    # its own curves are as long as the line it is placed on; the document's mask is as long as the family's sample
    monkeypatch.setattr(families, "instance_transforms", lambda path: {})
    doc = NS(fills=[(1, [[(0, -1, 0), (9, -1, 0), (9, 1, 0), (0, 1, 0)]], (1, 1, 1))], curves=[families.Curve(2, [(0, 0, 0), (9, 0, 0)])], members=set())
    recs = NS(of=lambda classes, ids: [])
    mask, line = families._visible_curves("model.rvt", {7: doc}, recs, 7, {}, {}, own=[families.Styled([(0, 0, 0), (2, 0, 0)])], along=True)
    assert mask.rings == [[(0, -1, 0), (2, -1, 0), (2, 1, 0), (0, 1, 0)]] and list(line) == [(0, 0, 0), (2, 0, 0)]


def test_a_line_based_mask_keeps_its_ends_and_goes_without_a_line():
    head = [(0, 0, 0), (1, 1, 0), (8, 1, 0), (9, 0, 0)]  # slanted ends, one long each
    assert families._along([head], [[(0, 0, 0), (9, 0, 0)]], [[(5, 0, 0), (9, 0, 0)]]) == [[(5, 0, 0), (6, 1, 0), (8, 1, 0), (9, 0, 0)]]
    assert families._along([head], [[(0, 0, 0), (9, 0, 0)]], []) is None


def test_a_familys_regions_keep_the_order_of_its_own_view():
    # a flow arrow's mask (36), made last and sent to the back in the family's view
    order = NS(objects=[NS(name="DrawOrderMgr", fields={"m_aDrawOrder": [ID(36)]})])
    recs = NS(of=lambda classes, ids: [5] if classes == ("DBViewPlan",) else [], graph=lambda i: order)
    got = families._draw_order(recs, NS(members=set()))
    assert sorted([24, 30, 36], key=lambda r: got.get(r, len(got))) == [36, 24, 30]


def test_a_hosts_parameter_drives_a_nested_types_parameter():
    # the type of the nested instance, not the instance, keeps what drives a type parameter: the
    # "PD" of a presence detector's symbol, off in its own family
    p = ("ParamElemFamily", [("ParamDefYesNo", {"m_caption": "IsVisiblePD"})])
    recs = Recs({
        1: ("FamilyInstance", [("FamilyInstance", {"m_masterSymbolId": ID(30)})]),
        30: ("FamilySymbol", [("FamilySymbol", {"m_familyId": ID(5)}),
                              ("FamilyParams", {"m_params": [{"m_paramId": ID(91), "m_int": 0}]}),
                              ("FamilyParametrizedElemParamsCell", {"m_paramDrivenData": [
                                  {"m_elemPropId": ID(91), "m_famParamId": ID(90), "m_bIsSymbol": False}]})]),
        90: p,
        91: p,
    })
    assert families.associated(recs, 1, {"IsVisiblePD": 1}) == {"IsVisiblePD": 1}
    assert families.associated(recs, 1, {}) == {}


def test_a_symbols_nested_text_prints_unless_the_instance_has_its_own(monkeypatch):
    # a meter's symbol nests the family of its "M"; a cable reference's type variant holds its label's "M1"
    move = np.array([[1, 0, 0, 2.0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1.0]])
    text = lambda said, param=None: families.FamilyText((1, 0, 0), (0, 1, 0), (1, 0, 0), [(said, False, False, 0, 0, None)], 9, "Arial", 0, None, param=param)
    docs = {7: NS(members={10}), 8: NS(members=set())}
    recs = NS(of=lambda classes, ids: sorted(ids), cls=lambda i: "DBViewDrafting", fields=lambda i: {"m_ownerDBViewId": ID(99), "m_categoryId": ID(-2000150)},
              graph=lambda i: None, params={})
    own: list = []
    for name, value in (("documents", lambda path, standalone=False: docs), ("records", lambda path: recs),
                        ("instance_transforms", lambda path: {1: np.eye(4), 10: move}), ("instance_family", lambda recs, i: {1: 7, 10: 8}[i]),
                        ("visibility", lambda recs, d: {}), ("evaluated", lambda recs, d, values: values),
                        ("instance_values", lambda recs, i, symbol=None: {}), ("nested_values", lambda recs, i, values: (8, {})),
                        ("family_texts", lambda path, fam, standalone=True: [text("X", param=5)] if fam == 8 else []),
                        ("_labelled", lambda recs, t, values: t), ("_variant_texts", lambda path, recs, i: own if i == 1 else []),
                        ("_saved_own", lambda path, recs, i: None), ("_visible_curves", lambda *a, **k: []), ("_line_based", lambda recs, i: False)):
        monkeypatch.setattr(families, name, value)
    drawn = lambda: [(t.lines[0][0], float(t.origin[0])) for _o, _m, _c, texts, _cat, i in families._sheet_annotations("model.rvt") if i == 1 for t in texts]
    assert drawn() == [("X", 3.0)]
    own.append(text("M1"))
    assert drawn() == [("M1", 1.0)]


def test_a_label_its_variant_does_not_hold_is_not_printed(monkeypatch):
    tag = lambda x, y: ("TagNoteData", {"m_orig": [x, y, 0.0]})
    recs = Recs({2: ("FamilySymbol", [("FamilySymbol", {}), tag(0.0001, -0.0001)]),
                 3: ("FamilySymbol", [("FamilySymbol", {"m_mirrored": True}), tag(0.0, -0.02)]),
                 4: ("FamilySymbol", [("FamilySymbol", {})])})
    monkeypatch.setattr(families, "records", lambda path: recs)
    label = lambda x, y, param=5: NS(param=param, origin=(x, y, 0.0))
    printed = lambda t, sid: families._printed_label(t, families._variant_labels("labels.rvt", sid))
    assert printed(label(0.0001, -0.0001), 2) and not printed(label(0.06, 0.037), 2)  # a panel's hidden second
    assert printed(label(0.06, 0.037, None), 2)  # a note, not a label
    assert printed(label(0.0, 0.02), 3)  # stored mirrored
    assert printed(label(0.06, 0.037), 4) and printed(label(0.06, 0.037), None)  # none held: as the document shows


def test_a_polylines_points_are_read_as_its_line():
    from rvt_prt.elements import savedgraphics as sg
    pts = sg._curve_points("GPolyLine", {"m_coord": [0, 0, 0, 1, 0, 0, 1, 2, 0]})
    assert pts.tolist() == [[0, 0, 0], [1, 0, 0], [1, 2, 0]]
    assert sg._curve_points("GPolyLine", {"m_coord": [0, 0, 0]}) is None


def test_a_label_of_several_parameters_shows_them_all():
    from rvt_prt.elements.titleblock import LabelPart
    recs = Recs({i: ("ParamElemFamily", [("ParamDefString", {"m_caption": name})]) for i, name in ((90, "Main"), (91, "Second"))})
    t = families.FamilyText((0, 0, 0), (0, 1, 0), (1, 0, 0), [("X", False, False, 0, 0, None), ("X", False, False, 0, 0, None)], 9, "Arial", 0,
                            None, param=90, parts=[LabelPart(90), LabelPart(91, line_break=True)])
    said = lambda values: [line[0] for line in families._labelled(recs, t, values).lines]
    assert said({"Main": "SP", "Second": "3"}) == ["SP", "3"]
    assert said({"Main": "SP", "Second": ""}) == ["SP"]
    assert said({}) == ["X", "X"]


def test_a_symbols_fills_lie_as_its_variants_do(monkeypatch):
    square = lambda s, colour=None: (setattr(c := families.Styled([(-s, -s, 0), (s, -s, 0), (s, s, 0)]), "fill", colour), setattr(c, "rings", [list(c)]), c)[-1]
    mask, disc, line = square(1.0, (1, 1, 1)), square(1.1, (0.5, 0.5, 0.5)), families.Styled([(0, 0, 0), (1, 0, 0)])
    saved = [square(1.1).rings, square(1.0).rings]
    monkeypatch.setattr(families, "_saved", lambda path: (None,))
    monkeypatch.setattr(families, "_variant", lambda recs, i: i)
    monkeypatch.setattr("rvt_prt.elements.savedgraphics.own_fills", lambda link, sym: saved if sym == 7 else saved[:1])
    recs = NS(fields=lambda i: {})
    drawn = lambda i: [id(c) for c in families._stacked("stacked.rvt", recs, i, [mask, disc, line])]
    assert drawn(7) == [id(disc), id(mask), id(line)]
    assert drawn(8) == [id(mask), id(disc), id(line)]  # one the variant does not hold


def test_a_label_of_a_text_parameter_left_empty_prints_nothing():
    recs = Recs({90: ("ParamElemFamily", [("ParamElemFamily", {}), ("ParamDefString", {"m_caption": "Mark"})]),
                 91: ("ParamElemFamily", [("ParamElemFamily", {}), ("ParamDefInteger", {"m_caption": "Count"})])})
    label = lambda param: families.FamilyText((0, 0, 0), (0, 1, 0), (1, 0, 0), [("N/C", False, False, 0, 0, None)], 9, "Arial", 0, None, param=param)
    assert families._labelled(recs, label(90), {"Mark": 0}).lines[0][0] == ""
    assert families._labelled(recs, label(91), {"Count": 0}).lines[0][0] == "N/C"


def _box_family():
    """A panel symbol 10 wide and 5 high, sized by two labelled dimensions, its width held about the
    origin by equal ones."""
    def dimension(along, ends, params, flags):
        points = [(e, 0.0, 0.0) if along == 0 else (0.0, e, 0.0) for e in ends]
        return ("LinearDimString", [
            ("LinearDimString", {"m_refPnts": points, "m_flags": flags, "m_ArrSegInfo": [{"m_paramId": ID(p)} for p in params]}),
            ("GLine", {"m_dirVec": (1.0, 0.0, 0.0) if along == 0 else (0.0, 1.0, 0.0)})])
    name = lambda text: ("ParamElemFamily", [("ParamElemFamily", {}), ("ParamDefValue", {"m_name": text, "m_caption": text})])
    recs = Recs({1: dimension(0, (5.0, -5.0), (20,), 12), 2: dimension(0, (-5.0, -2.5, 0.0, 2.5, 5.0), (-1,) * 4, 0x8C),
                 3: dimension(1, (0.0, 5.0), (21,), 12), 20: name("Width"), 21: name("Height")})
    recs.sizes = {}
    return recs, NS(family_id=7, members={1, 2, 3})


def test_a_nested_symbol_takes_the_size_its_host_asks_for(monkeypatch):
    recs, d = _box_family()
    monkeypatch.setattr(families, "_caption", lambda recs, i: {20: "Width", 21: "Height"}.get(i))
    sized = families._sized(recs, d, {"Width": 12.0, "Height": 6.0})
    assert np.allclose([sized(p) for p in ((-5.0, 5.0, 0.0), (2.5, 0.0, 0.0), (1.0, 1.0, 0.0))],
                       [(-6.0, 6.0, 0.0), (3.0, 0.0, 0.0), (1.0, 1.0, 0.0)])
    assert families._sized(recs, d, {"Width": 10.0, "Height": 5.0}) is None  # as its document has it
    assert families._sized(recs, d, {}) is None


def test_sizes_that_cannot_all_be_met_move_nothing(monkeypatch):
    recs, d = _box_family()
    recs.records[4] = ("LinearDimString", [(n, dict(f)) for n, f in recs.records[1][1]])
    recs.records[4][1][0][1]["m_ArrSegInfo"] = [{"m_paramId": ID(21)}]  # the width again, labelled Height
    d.members = {1, 2, 3, 4}
    monkeypatch.setattr(families, "_caption", lambda recs, i: {20: "Width", 21: "Height"}.get(i))
    assert families._sized(recs, d, {"Width": 12.0, "Height": 6.0}) is None
