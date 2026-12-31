"""Tag leaders: where one attached to an element ends, and how it is drawn."""
from types import SimpleNamespace

import pytest

from rvt_prt import pdf
from rvt_prt.elements import annotations
from rvt_prt.elements.families import FamilyText
from rvt_prt.elements.titleblock import LabelPart
from rvt_prt.model import units
from rvt_prt.render import annotate, state

ID = lambda i: {"m_id": {"m_id64": i}}
DUCT = SimpleNamespace(objects=[SimpleNamespace(name="RbsDuctCurve", fields={}), SimpleNamespace(name="GLine", fields={
    "m_origin": [0.0, 10.0, 3.0], "m_dirVec": [1.0, 0.0, 0.0], "m_endParams": [0.0, 20.0]})])
UNIT = SimpleNamespace(objects=[SimpleNamespace(name="FamilyInstance", fields={}), SimpleNamespace(
    name="InstanceInfo", fields={"m_Trf": {"m_or": [5.0, 5.0, 0.0]}})])


@pytest.mark.parametrize("elbow, end", [((4.0, 6.0), (4.0, 10.0)), ((-3.0, 8.0), (0.0, 10.0)), ((30.0, 10.0), (20.0, 10.0))])
def test_an_attached_leader_ends_on_the_centreline_nearest_its_elbow(elbow, end):
    line = annotations._centreline(DUCT)
    assert annotations.nearest(elbow, *line) == pytest.approx(end)


def test_a_family_instance_is_reached_at_its_origin_and_an_unread_element_has_no_leader(monkeypatch):
    monkeypatch.setattr(annotations, "_leader_end", lambda *a: None)
    from rvt_prt.core import objgraph
    monkeypatch.setattr(objgraph, "channel_bodies", lambda path, channel=103: {7: UNIT})
    monkeypatch.setattr(objgraph, "decoder", lambda path: SimpleNamespace(graph=lambda body: body))
    tags = [annotations.Tag(1, 9, (0.0, 0.0, 0.0), on, leader=((2.0, 0.0, 0.0), (0.0, 0.0, 0.0)), attached=True) for on in (7, 8)]
    annotations._leaders("m", tags)
    assert tags[0].leader[1] == (5.0, 5.0, 0.0) and tags[0].outlined and tags[1].leader is None


def test_a_leader_ends_in_its_types_style(monkeypatch):
    doubles = SimpleNamespace(name="ParamValueSetDouble", fields={"m_paramSet": [{"m_paramId": ID(-1006414), "m_value": 0.0104}]})
    symbol = SimpleNamespace(objects=[SimpleNamespace(name="ParamValueSetElementId", fields={
        "m_paramSet": [{"m_paramId": ID(annotations.LEADER_ARROWHEAD), "m_value": ID(3)}]})])
    style = SimpleNamespace(objects=[SimpleNamespace(name="LeaderStyle", fields={"m_tickType": 7, "m_arrowFilled": 1}), doubles])
    end = annotations._leader_end(SimpleNamespace(graph=lambda body: body), {2: symbol, 3: style}, 2)
    assert end == annotations.LeaderEnd(7, 0.0104, 0.0, True)


def lines(monkeypatch, end=None, **kw):
    monkeypatch.setattr(state, "LINK_ITEMS", [])
    v = SimpleNamespace(view_basis=((1, 0, 0), (0, 1, 0), (0, 0, 1)), view_origin=(0, 0, 0), scale=1 / 72 / 12 * 10, offset=(0.1, 0.1),
                        halftones=frozenset())
    page = pdf.new_document().new_page(width=400, height=400)
    t = annotations.Tag(1, 9, (0.0, 0.0, 0.0), 5, text="8", end=end, **kw)  # 10 points a foot
    annotate._draw_tag_leader(page, v, t, {})
    return pdf.page_drawings(page)


def test_a_leader_starts_at_the_labels_box_and_ends_in_a_heavy_bar(monkeypatch):
    drawn = lines(monkeypatch, annotations.LeaderEnd(7, 9 / 864), leader=((0.0, 3.0, 0.0), (0.0, 9.0, 0.0)))
    thin, heavy = sorted(drawn, key=lambda d: d["width"])
    assert (round(thin["width"], 2), round(heavy["width"], 2)) == (0.24, 2.52)
    ys = [p.y for i in thin["items"] for p in i[1:3]]
    assert max(ys) - min(ys) == pytest.approx(90 - annotate.TAG_SIZE_PT * annotate.ARIAL_LINE / 2, abs=0.01)
    bar = heavy["items"][0]
    assert abs(bar[1].y - bar[2].y) == pytest.approx(9.0, abs=0.01) and min(bar[1].y, bar[2].y) == pytest.approx(min(ys), abs=0.01)


@pytest.mark.parametrize("elbow, starts", [(-6.0, 0.0), (9.0, 2.0)])
def test_a_leader_stops_at_the_edge_of_a_label_beside_the_head(monkeypatch, elbow, starts):
    """A left-aligned label 2 points right of the head: from the left to the head, from the right to its far edge."""
    label = FamilyText((2 / 864, 4 / 864, 0), (0, 1, 0), (1, 0, 0), [], 7.0, "Arial", 0x240, None)
    drawn, = lines(monkeypatch, leader=((elbow, 0.0, 0.0), (elbow * 2, 0.0, 0.0)), graphics=([], [(label, [LabelPart(5)])]), values={5: "150 mm"})
    if elbow > 0:
        starts += annotate.text_len("150 mm", ("Arial", False, False), 7.0)
    xs = [p.x - 0.1 * 864 for i in drawn["items"] for p in i[1:3]]
    assert min(xs, key=abs) == pytest.approx(starts, abs=0.02)


def test_a_leader_the_label_covers_is_not_drawn(monkeypatch):
    assert not lines(monkeypatch, leader=((0.0, 0.0, 0.0), (0.0, 0.3, 0.0)))


@pytest.mark.parametrize("inches, accuracy, text", [
    (8, 1.0, '8"'), (18, 0.125, '18"'), (1.5, 0.125, '1 1/2"'), (0.75, 0.125, '3/4"'), (0, 0.25, '0"'), (4.13, 0.25, '4 1/4"')])
def test_a_size_in_fractional_inches(inches, accuracy, text):
    assert units.format_number(inches / 12, ("fractionalInches", "inchDoubleQuote", accuracy), True) == text
