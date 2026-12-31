"""Worksets: the file's tables (core/partitions.py) and what a view hides (model/worksets.py)."""
import struct
from types import SimpleNamespace

from rvt_prt.core import partitions
from rvt_prt.geometry.linkgeom import Item
from rvt_prt.model import worksets

G1, G2, G3 = b"\x01" * 16, b"\x02" * 16, b"\x03" * 16


def _partition_table(entries):
    out = struct.pack("<HII", 0x0C40, 1, len(entries))
    for guid, wid, name in entries:
        out += guid + struct.pack("<IIIiIB", wid, 12, 12, -1, 0, 0) + struct.pack("<I", len(name))
        out += name.encode("utf-16-le") + struct.pack("<I", 1)
    return out


def _elem_table(rows):
    out = struct.pack("<HI", 0x0583, len(rows))
    for eid, ws in rows:
        out += struct.pack("<Q", eid + 7) + bytes(12) + struct.pack("<QqI", eid, -1, ws)
    return out + bytes(24)


def _file(monkeypatch, streams):
    """A file of these inflated streams (the tables are cached per path: a fresh path each test)."""
    rf = SimpleNamespace(inflated=lambda name: streams[name])
    monkeypatch.setattr(partitions.container, "open_file", lambda path: rf)


def test_the_tables_give_each_workset_and_each_elements_workset(monkeypatch):
    _file(monkeypatch, {
        "Global/PartitionTable": _partition_table([(G1, 0, "Architecture"), (G2, 981, "Ventilation"), (G3, 14200, 'View "Plan"')]),
        "Global/ElemTable": _elem_table([(5, 0), (9, 981), (12, 14200)]),
    })
    assert partitions.table("ws-a.rvt") == {G1: 0, G2: 981, G3: 14200}
    assert partitions.elements("ws-a.rvt") == {5: 0, 9: 981, 12: 14200}


def test_a_file_never_shared_has_no_worksets(monkeypatch):
    _file(monkeypatch, {
        "Global/PartitionTable": _partition_table([(G1, 0, "Workset1")]),
        "Global/ElemTable": _elem_table([(5, 0), (9, 0)]),
    })
    assert partitions.elements("ws-b.rvt") == {}


def test_a_table_not_of_this_layout_gives_no_worksets(monkeypatch):
    _file(monkeypatch, {
        "Global/PartitionTable": _partition_table([(G1, 0, "A"), (G2, 981, "B")]),
        "Global/ElemTable": _elem_table([(9, 0), (5, 981)]),  # ids not rising: another frame
    })
    assert partitions.elements("ws-c.rvt") == {}


def test_a_view_hides_the_worksets_it_or_its_template_turns_off(monkeypatch):
    monkeypatch.setattr(worksets.table, "table", lambda path: {G1: 0, G2: 981, G3: 990})
    views = {1: (frozenset({G2}), frozenset({G1, G2}), None), 2: (frozenset(), frozenset(), 3),
             3: (frozenset({G3}), frozenset({G3}), None), 4: (frozenset(), frozenset({G1}), 3)}
    monkeypatch.setattr(worksets, "views", lambda path: views)
    monkeypatch.setattr(worksets, "hidden_by_default", lambda path: frozenset())
    assert worksets.view_hidden("m", 1) == {981}
    assert worksets.view_hidden("m", 2) == {990}  # names none: its template's
    assert worksets.view_hidden("m", 4) == frozenset()  # names some, hides none
    items = [Item("IfcWall", None, None, "", 0, None, "", tag=t, workset=w) for t, w in ((1, 0), (2, 981), (3, None))]
    assert [i.tag for i in worksets.visible(items, worksets.view_hidden("m", 1))] == [1, 3]


def test_a_workset_a_view_does_not_name_takes_its_own_setting(monkeypatch):
    """Not visible in all views: hidden, unless the view, or its template, says it is shown."""
    monkeypatch.setattr(worksets.table, "table", lambda path: {G1: 0, G2: 981, G3: 990})
    views = {1: (frozenset({G2}), frozenset({G1, G2}), None), 2: (frozenset(), frozenset({G3}), None),
             3: (frozenset(), frozenset(), 2), 4: (frozenset(), frozenset(), None)}
    monkeypatch.setattr(worksets, "views", lambda path: views)
    monkeypatch.setattr(worksets, "hidden_by_default", lambda path: frozenset({G3}))
    assert worksets.view_hidden("m", 1) == {981, 990}
    assert worksets.view_hidden("m", 2) == worksets.view_hidden("m", 3) == frozenset()
    assert worksets.view_hidden("m", 4) == {990}


def test_a_file_not_workshared_hides_nothing(monkeypatch):
    monkeypatch.setattr(worksets.table, "table", lambda path: {G1: 0})
    assert worksets.view_hidden("m", 1) is None
