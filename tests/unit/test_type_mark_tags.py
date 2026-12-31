"""Tags labelled from what they tag and its type (annotations._labelled), such as a Type Mark."""
from types import SimpleNamespace

import pytest

from rvt_prt.elements import annotations, families, roomtags
from rvt_prt.elements.titleblock import LabelPart
from rvt_prt.model import filters
from rvt_prt.render import annotate, state

TYPE_MARK, WIDTH, TAGS = -1001405, -1140122, -2005008


@pytest.fixture
def model(monkeypatch):
    """Two tag types: 20 labels the Type Mark, 21 a width (a number, which `texts` gives none of) and the mark."""
    graphics = {20: ([], [("text", [LabelPart(TYPE_MARK)])]), 21: ([], [("text", [LabelPart(WIDTH), LabelPart(TYPE_MARK)])])}
    family = {"m_familyId": {"m_id": {"m_id64": 30}}}
    records = {20: family, 21: family, 30: {"m_categoryId": {"m_id": {"m_id64": TAGS}}}}
    monkeypatch.setattr(families, "documents", lambda path: {})
    monkeypatch.setattr(families, "records", lambda path: SimpleNamespace(fields=lambda e: records[e]))
    monkeypatch.setattr(roomtags, "_graphics", lambda path, docs, recs, symbol: graphics.get(symbol))
    monkeypatch.setattr(filters, "texts", lambda path, params, ids: {5: {TYPE_MARK: "L1"}} if TYPE_MARK in params else {})
    return graphics


def tag(symbol, tagged=5, **kw):
    return annotations.Tag(1, 9, (0.0, 0.0, 0.0), tagged, symbol_id=symbol, **kw)


def test_a_tag_takes_its_labels_parameters_from_the_tagged_type(model):
    tags = [tag(20), tag(20, tagged=6)]
    annotations._labelled("m", tags, {})
    assert tags[0].values == {TYPE_MARK: "L1"} and tags[0].graphics is model[20] and tags[0].category == TAGS
    assert tags[1].values == {}  # its type has no mark: an empty label


def test_a_label_naming_a_number_and_a_turned_tag_are_left_out(model):
    tags = [tag(21), tag(20, level=False), tag(22)]
    annotations._labelled("m", tags, {})
    assert [t.graphics for t in tags] == [None, None, None]


def test_the_tag_draws_where_its_view_shows_its_category(monkeypatch):
    put = []
    monkeypatch.setattr(annotate, "_draw_tag_family", lambda page, drawn, origin, values, pale: put.append((origin, values, pale)) or 1)
    v = SimpleNamespace(view_id=9, view_basis=((1, 0, 0), (0, 1, 0), (0, 0, 1)), view_origin=(0, 0, 0), crop=(-5, -5, 5, 5), scale=0.02,
                        offset=(0.1, 0.2), hidden_elements=frozenset(), halftones=frozenset({TAGS}))
    page = SimpleNamespace(rect=SimpleNamespace(height=100))
    t = tag(20, values={TYPE_MARK: "L1"}, graphics=([], []), category=TAGS)
    monkeypatch.setattr(state, "HIDDEN", {})
    assert annotate.draw_tags(page, v, [t], {}) == 1 and put == [((0.1, 0.2), {TYPE_MARK: "L1"}, True)]
    monkeypatch.setattr(state, "HIDDEN", {9: {TAGS}})
    assert annotate.draw_tags(page, v, [t], {}) == 0


def test_a_trays_size_fills_its_label(model):
    t = tag(21)
    annotations._labelled("m", [t], {5: {WIDTH: "150 mm"}})
    assert t.values == {TYPE_MARK: "L1", WIDTH: "150 mm"} and t.graphics is model[21]
