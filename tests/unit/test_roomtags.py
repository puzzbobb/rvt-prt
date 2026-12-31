"""Unit tests for room tags: a tag naming a room in a linked model shows that room; a tag type's
labels are filled with the room's name and number."""
from rvt_prt.core import container
from rvt_prt.elements import roomtags
from rvt_prt.geometry import links
from rvt_prt.model import spaces


def _space(eid, number, name):
    return spaces.Space(eid, number, name, level_id=1, circuit=None)


def test_linked_room_names(monkeypatch, tmp_path):
    (tmp_path / "Plumbing.rvt").write_bytes(b"")
    monkeypatch.setattr(links, "LINK_DIR", None)
    monkeypatch.delenv("RVT_PRT_LINKS", raising=False)
    found = links.Link(100, 10, "Plumbing", "Plumbing.rvt", folder=tmp_path)
    gone = links.Link(200, 20, "Electrical", "Electrical.rvt", folder=tmp_path)
    monkeypatch.setattr(links, "read", lambda rf, path: [found, gone])
    monkeypatch.setattr(container, "RevitFile", lambda path: path)
    monkeypatch.setattr(spaces, "read", lambda rf, path: [_space(7, "P05", "Utility")])
    tags = [
        roomtags.RoomTag(1, 9, None, (0, 0, 0), number="1", name="Host room"),
        roomtags.RoomTag(2, 9, None, (0, 0, 0), number="E1", name="Sits in", linked=(100, 7)),
        roomtags.RoomTag(3, 9, None, (0, 0, 0), number="E2", name="Link gone", linked=(200, 7)),
        roomtags.RoomTag(4, 9, None, (0, 0, 0), number="E3", name="Id gone", linked=(100, 8)),
    ]
    out = roomtags._linked_names(None, "model.rvt", tags)
    assert [(t.number, t.name) for t in out] == [("1", "Host room"), ("P05", "Utility"), ("E2", "Link gone"), ("E3", "Id gone")]


def test_tag_family_labels(monkeypatch):
    from rvt_prt.elements.families import FamilyText
    from rvt_prt.elements.titleblock import LabelPart
    from rvt_prt.render import annotate
    drawn = []
    monkeypatch.setattr(annotate, "_draw_family", lambda page, place, curves, texts, pale=False: drawn.append((place((0.01, 0.02)), texts)))
    sample = [("Name", True, False, 0, 0, None), ("101", False, False, 0, 0, None)]
    both = FamilyText((0, 0, 0), (0, 1, 0), (1, 0, 0), sample, 7.0, "Verdana", 0x2481, "centre", param=roomtags.ROOM_NAME)
    area = FamilyText((0, -0.04, 0), (0, 1, 0), (1, 0, 0), [("150 SF",)], 7.0, "Verdana", 0x2481, "centre", param=-1006902)
    labels = [(both, [LabelPart(roomtags.ROOM_NAME), LabelPart(roomtags.ROOM_NUMBER, line_break=True)]),
              (area, [LabelPart(-1006902)])]
    tag = roomtags.RoomTag(1, 9, None, (0, 0, 0), number="P04", name="Storage")
    annotate._draw_tag_family(None, ([], labels), (1.0, 2.0), tag)
    (where, texts), = drawn
    assert where == (1.01, 2.02)
    assert [t.lines for t in texts] == [[("Storage", True, False, 0, 0, None), ("P04", False, False, 0, 0, None)]]
