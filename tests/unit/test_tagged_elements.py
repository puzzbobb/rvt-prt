"""What a tag tags: drawn only where its view shows it, and read from a linked model's file."""
import pathlib
from types import SimpleNamespace

import numpy as np
import pytest

from rvt_prt.core import diskcache
from rvt_prt.elements import annotations
from rvt_prt.geometry import linkgeom, links
from rvt_prt.render import annotate, state

TRAY = -2008130


def view(**kw):
    return SimpleNamespace(**{**dict(view_id=9, view_range=(0.0, 1.0, 4.0, 0.0, 10.0), phase=None, options=None, worksets=frozenset(),
                                     hidden_elements=frozenset()), **kw})


@pytest.fixture
def tagged(monkeypatch):
    """A tag of element 5, a tray from `lo` to `hi`."""
    def make(lo, hi, workset=None):
        verts = np.array([[0, 0, lo], [1, 0, lo], [1, 1, hi]], float)
        item = linkgeom.Item("", verts, np.array([(0, 1, 2)]), "", TRAY, np.eye(4), "", 5, own=5, workset=workset)
        tag = annotations.Tag(1, 9, (0.0, 0.0, 0.0), 5, text="150 mm")
        monkeypatch.setattr(state, "TAGGED", annotate.tagged_elements([tag], [], [([item], {}, None, [])]))
        return tag
    monkeypatch.setattr(state, "HIDDEN", {})
    monkeypatch.setattr(state, "HIDDEN_FILTERS", {})
    return make


@pytest.mark.parametrize("lo, hi, shown", [(5, 6, True), (-1, 0, True), (-2, -1, False), (11, 12, False)])
def test_a_tag_goes_with_what_lies_outside_the_views_range(tagged, lo, hi, shown):
    assert annotate._shows_tagged(view(), tagged(lo, hi)) is shown


def test_a_tag_goes_with_what_its_view_hides(tagged, monkeypatch):
    tag = tagged(5, 6, workset=3)
    assert not annotate._shows_tagged(view(worksets=frozenset({3})), tag)
    assert not annotate._shows_tagged(view(hidden_elements=frozenset({5})), tag)
    monkeypatch.setattr(state, "HIDDEN", {9: {TRAY}})
    assert not annotate._shows_tagged(view(), tag)


def test_a_tag_of_an_element_not_placed_is_kept(tagged):
    tag = tagged(11, 12)
    tag.tagged = 6
    assert annotate._shows_tagged(view(), tag)


def test_a_linked_elements_tag_is_told_from_its_file(monkeypatch):
    tag = lambda i, to: annotations.Tag(i, 9, (0.0, 0.0, 0.0), 70, linked=(70, to), attached=True, leader=((4.0, 0.0, 0.0), (0.0,) * 3))
    link = SimpleNamespace(instance_id=70, path=pathlib.Path("l.rvt"), origin=(0.0, 100.0, 0.0), axes=((0.0, 1.0, 0.0), (-1.0, 0.0, 0.0), (0.0, 0.0, 1.0)))
    kept = [tag(1, 5), tag(2, 6)]
    monkeypatch.setattr(annotations, "_disk_tags", lambda rf, path: kept)
    monkeypatch.setattr(links, "read", lambda rf, path: [link])
    monkeypatch.setattr(diskcache, "cached", lambda path, name, modules, make: ({5: (4 / 12, 4 / 12, True)}, {}, {5: ((0.0, 0.0, 0.0), (10.0, 0.0, 0.0))}))
    monkeypatch.setattr(annotations.units, "project_formats", lambda path: {})
    duct, unknown = annotations.tags(None, "m.rvt")
    assert duct.text == '4"\u00f8'
    assert duct.axis == ((0.0, 100.0, 0.0), (0.0, 110.0, 0.0))  # the link's x runs along the model's y
    assert duct.leader[1] == pytest.approx((0.0, 100.0, 0.0))
    assert unknown.text is None and unknown.leader is None
    assert kept[0].text is None  # the cached tags as they were
