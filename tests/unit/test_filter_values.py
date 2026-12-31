"""The type names, family names and text parameters view filters test (filters.values)."""
from types import SimpleNamespace

import numpy as np

from rvt_prt.core import diskcache, objgraph
from rvt_prt.elements import gelements
from rvt_prt.geometry import linkgeom
from rvt_prt.model import filters

TRAY, COMMENTS, OWN = -2008130, -1010105, 4180  # OST_CableTray, the type's comments, a project parameter
ID = lambda i: {"m_id": {"m_id64": i}}
LADDER = filters.Filter(1, "Ladders", frozenset({TRAY}), [(filters.TYPE_NAME, "FilterStringEquals", "LADDER")],
                        ("rule", filters.TYPE_NAME, "FilterStringEquals", "LADDER"))


def graph(root, name=None, texts=()):
    objects = [SimpleNamespace(name="CableTray", fields=root)]
    if name:
        objects.append(SimpleNamespace(name="SymbolInfo", fields={"m_name": name}))
    if texts:
        objects.append(SimpleNamespace(name="ParamValueSetAString", fields={
            "m_paramSet": [{"m_paramId": ID(p), "m_value": v} for p, v in texts]}))
    return SimpleNamespace(objects=objects)


def model(monkeypatch):
    bodies = {10: graph({"m_idType": ID(20)}, texts=[(OWN, "A")]), 11: graph({"m_masterSymbolId": ID(20)}), 12: graph({"m_idType": ID(20)}),
              20: graph({"m_familyId": ID(30)}, "LADDER", [(COMMENTS, "power"), (-5, "not asked for")]), 30: {"m_name": "Trays"}}
    monkeypatch.setattr(gelements, "categories", lambda path: {10: TRAY, 11: TRAY, 12: TRAY, 20: TRAY, 13: -1})
    monkeypatch.setattr(objgraph, "channel_bodies", lambda path, channel=103: bodies)
    monkeypatch.setattr(objgraph, "decoder", lambda path: SimpleNamespace(graph=lambda body: body))
    monkeypatch.setattr(objgraph, "root", lambda path, body: body)
    monkeypatch.setattr(diskcache, "cached", lambda path, name, modules, compute: compute())
    rules = [(p, "FilterStringEquals", "x") for p in (filters.TYPE_NAME, filters.FAMILY_NAME, COMMENTS, OWN)]
    monkeypatch.setattr(filters, "read", lambda rf, path: {1: filters.Filter(1, "f", frozenset({TRAY}), rules)})


def test_an_element_has_its_types_names_and_texts_and_its_own(monkeypatch):
    model(monkeypatch)
    got = filters.values(None, "m")
    typed = {filters.TYPE_NAME: "LADDER", filters.FAMILY_NAME: "Trays", COMMENTS: "power"}
    assert got == {10: {**typed, OWN: "A"}, 11: typed, 12: typed}
    assert got[11] is got[12]


def test_a_links_elements_have_no_project_parameters_of_the_host(monkeypatch):
    model(monkeypatch)
    assert OWN not in filters.values(None, "m", "link")[10]


def test_a_filter_on_a_types_name_hides_its_elements_in_a_plan():
    verts = np.array([(0, 0, 1), (4, 0, 1), (4, 1, 1), (0, 1, 1)], float)
    tray = linkgeom.Item("IfcCableCarrierSegment", verts, np.array([(0, 1, 2), (0, 2, 3)]), "", TRAY, np.eye(4), "", 1)
    draw = lambda name: linkgeom.plan_lines([tray._replace(values={filters.TYPE_NAME: name})], 0.0, 4.0, filters=[LADDER])[1]
    assert draw("BASKET") and not draw("LADDER")
