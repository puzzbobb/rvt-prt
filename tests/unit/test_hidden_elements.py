"""Elements a view hides one by one (Hide in View > Elements): views.hidden_elements."""
from types import SimpleNamespace

from rvt_prt.core import objgraph
from rvt_prt.geometry.linkgeom import Item
from rvt_prt.model import views
from rvt_prt.render import linework


def eid(n):
    return {"m_id": {"m_id64": n}}


def test_a_views_list_is_read(monkeypatch):
    def graph(ids):
        return SimpleNamespace(objects=[SimpleNamespace(name="HiddenElementsViewSettings", fields={"m_hiddenElements": ids})])
    monkeypatch.setattr(objgraph, "elements", lambda path, classes: [(1, graph([eid(7), eid(-1), eid(8)])), (2, graph([]))])
    assert views._hidden_elements("m") == {1: {7, 8}}


def test_a_hidden_element_is_the_hosts_not_a_links_of_the_same_id():
    def item(tag, own):
        return Item("IfcWall", None, None, None, None, None, None, tag=tag, own=own)
    host, other, linked = item(7, 7), item(9, 9), item(7, None)
    v = SimpleNamespace(phase=None, options=None, worksets=None, hidden_elements=frozenset({7}))
    assert linework.in_view([host, other, linked], v) == [other, linked]
    footprints = [SimpleNamespace(element_id=7), SimpleNamespace(element_id=9)]
    assert linework.in_view(footprints, v, phase=False) == footprints[1:]
