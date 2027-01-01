"""Elevation markers drawn by their family: where they show, and what their labels say."""
from types import SimpleNamespace

import pytest

from rvt_prt.elements import datums
from rvt_prt.elements.families import FamilyText
from rvt_prt.render import annotate

FLAT = lambda p: p  # noqa: E731


def plan(bottom, cut, top):
    return SimpleNamespace(view_id=9, view_basis=((1, 0, 0), (0, 1, 0), (0, 0, 1)), view_origin=(0, 0, 0), crop=(0, 0, 10, 10), scale=0.01,
                           offset=(0, 0), hidden_elements=frozenset(), view_range=(bottom, bottom, cut, top, top))


@pytest.mark.parametrize("extent, shown", [((3.5, 20), True), ((4.5, 20), False), ((-9, 0.5), True), ((-9, -1), False)])
def test_a_marker_shows_where_the_plans_range_reaches_its_view(monkeypatch, extent, shown):
    marker = ((5.0, 5.0, 0.0), 0.01, [((0.0, 1.0, 0.0), (*extent, 0.005), 70, 71)], 7)
    monkeypatch.setattr(datums, "read", lambda path: ([marker], [], []))
    v = plan(0.0, 1.2, 4.0)
    assert bool(datums.plan_marks(v, "m")) == shown
    arrows = datums.plan_marks(v, "m", families={7: (None, {71: (False, (1.0, 0.0, 0.0), "North", None)})})
    assert [(k, view) for k, _d, view in arrows] == ([("arrow", 70)] if shown else [])


def label(flags, base=(1.0, 0.0, 0.0), up=(0.0, 1.0, 0.0)):
    fields = dict(element_id=1, origin=(0.0, 0.0, 0.0), base=base, up=up, flags=flags, align="left", lines=[("?", None)])
    t = FamilyText.__new__(FamilyText)
    for name in FamilyText.__dataclass_fields__:
        object.__setattr__(t, name, fields.get(name))
    return t


def test_a_label_says_its_parameters_on_their_lines():
    said = {annotate.MARK_DETAIL: "2", annotate.MARK_SHEET: "A-201", annotate.MARK_NAME: ""}
    both = annotate._mark_label(label(0x240), [(annotate.MARK_DETAIL, False), (annotate.MARK_SHEET, True)], said, FLAT)
    assert [line[0] for line in both.lines] == ["2", "A-201"]
    assert annotate._mark_label(label(0x240), [(annotate.MARK_NAME, False)], said, FLAT) is None


def test_an_upside_down_label_is_turned_to_be_read():
    half_turn = lambda p: (-p[0], -p[1], 0.0)
    t = annotate._mark_label(label(0x240), [], {}, half_turn)
    assert t.base[:2] == pytest.approx((1, 0)) and t.up[:2] == pytest.approx((0, 1))
    assert t.flags == 0x900  # left and top, now right and bottom
