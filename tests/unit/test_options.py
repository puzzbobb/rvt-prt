"""Design options: which options a view shows, and the elements it keeps (model/options.py)."""
from rvt_prt.geometry.linkgeom import Item
from rvt_prt.model import options

# two sets: 10 (primary 11, other 12) and 20 (primary 21, others 22, 23); view 1 chooses nothing,
# view 2 chooses 22 in set 20, view 3 none of its own but its template (4) chooses 12
SETS = {11: 10, 12: 10, 21: 20, 22: 20, 23: 20}
MAINS = {10: 11, 20: 21}
VIEWS = {1: ((), None), 2: (((20, 22),), None), 3: ((), 4), 4: (((10, 12),), None)}


def _stub(monkeypatch, sets=SETS):
    options.project.cache_clear()
    monkeypatch.setattr(options, "project", lambda path: (sets, MAINS, VIEWS))


def test_a_view_shows_each_sets_primary_option(monkeypatch):
    _stub(monkeypatch)
    assert options.view_shows("m", 1) == {11, 21}
    assert options.view_shows("m", 99) == {11, 21}  # a view not read: as one choosing nothing


def test_an_option_a_view_chooses_replaces_its_sets_primary(monkeypatch):
    _stub(monkeypatch)
    assert options.view_shows("m", 2) == {11, 22}
    assert options.view_shows("m", 3) == {12, 21}  # its template's choice


def test_a_model_without_options_shows_everything(monkeypatch):
    _stub(monkeypatch, sets={})
    assert options.view_shows("m", 1) is None
    items = [Item("IfcWall", None, None, "", 0, None, "", tag=1, option=None)]
    assert options.visible(items, None) is items


def test_elements_of_options_a_view_does_not_show_are_left_out(monkeypatch):
    _stub(monkeypatch)
    items = [Item("IfcWall", None, None, "", 0, None, "", tag=t, option=o) for t, o in ((1, None), (2, 11), (3, 12), (4, 22))]
    assert [i.tag for i in options.visible(items, options.view_shows("m", 1))] == [1, 2]
    assert [i.tag for i in options.visible(items, options.view_shows("m", 2))] == [1, 2, 4]


def test_a_nested_component_is_in_the_option_of_the_instance_it_is_nested_in():
    read = {1: (12, None), 2: (-4, 1), 3: (-4, 2), 4: (-4, 5), 5: (-1, None), 6: (-4, 99), 7: (-4, 8), 8: (-4, 7), 9: (None, None)}
    assert options._with_nested(read) == {1: 12, 2: 12, 3: 12}
    assert options._number({"m_id": {"m_id64": -4}}) == -4 and options._number(None) is None


def test_a_views_options_key_its_kept_linework():
    from types import SimpleNamespace

    from rvt_prt.render import linework
    key = linework._options_key(SimpleNamespace(options=frozenset({22, 11}), worksets=frozenset({5}), hidden_elements=frozenset({9, 8})))
    assert key == ((11, 22), (5,), (8, 9))
    hash(key)  # part of the section lines' in-memory key
