"""Where a grid's line starts and stops, and how a line pattern is laid along it."""
from types import SimpleNamespace

import numpy as np
import pytest

from rvt_prt import pdf
from rvt_prt.elements import families, grids
from rvt_prt.render import annotate, state
from rvt_prt.render.primitives import dash_spans

CENTRE = (36.0, 9.0, 9.0, 9.0)


@pytest.mark.parametrize("length, end", [(1881.27, 45.135), (854.63, 35.815)])  # Revit's print of Snowdon's M103
def test_a_pattern_has_the_same_dash_at_both_ends(length, end):
    spans = dash_spans(length, CENTRE)
    assert spans[0] == pytest.approx((0, end), abs=0.01) and spans[-1] == pytest.approx((length - end, length), abs=0.01)
    gaps = [b[0] - a[1] for a, b in zip(spans, spans[1:])]
    assert gaps == pytest.approx([9.0] * len(gaps))
    assert [b - a for a, b in spans[1:-1]] == pytest.approx(([9.0, 36.0] * len(spans))[:len(spans) - 2])


def test_a_line_of_one_repeat_and_one_shorter():
    assert dash_spans(18.0, (9.0, 9.0)) == [(0.0, 4.5), (13.5, 18.0)]
    assert dash_spans(17.0, (9.0, 9.0)) == [(0.0, 17.0)]


@pytest.mark.parametrize("boxed, ends", [(False, (20, 80)), (True, (10, 90))])
def test_only_a_scope_boxs_grid_runs_past_its_ends(monkeypatch, boxed, ends):
    monkeypatch.setattr(state, "PLAN_VIEWS", {9})
    monkeypatch.setattr(state, "PEN_PATH", None)
    monkeypatch.setattr(state, "GRID_TYPES", {3: grids.GridType(10 / 72 / 12, None)})
    v = SimpleNamespace(view_id=9, view_basis=((1, 0, 0), (0, 1, 0), (0, 0, 1)), view_origin=(0, 0, 0), crop=(0, 0, 100, 100),
                        scale=1 / 72 / 12, offset=(0, 0), hidden_elements=frozenset(), halftones=frozenset())
    page = pdf.new_document().new_page(width=100, height=100)
    annotate.draw_grids(page, [v], [grids.Grid(1, "A", (20.0, 50.0), (80.0, 50.0), 3, boxed=boxed)])
    [line] = pdf.page_drawings(page)
    assert (line["rect"].x0, line["rect"].x1) == pytest.approx(ends, abs=0.6)


def test_a_scope_box_is_read_from_the_grids_parameter():
    ident = lambda v: {"m_id": {"m_id64": v}}
    record = lambda param, value: SimpleNamespace(objects=[SimpleNamespace(
        name="ParamValueSetElementId", fields={"m_paramSet": [{"m_paramId": ident(param), "m_value": ident(value)}]})])
    assert grids._boxed(record(grids.SCOPE_BOX, 77))
    assert not grids._boxed(record(grids.SCOPE_BOX, -1)) and not grids._boxed(record(-5, 77))


def test_a_patterned_grid_is_unbroken_pieces_with_a_dash_at_each_end(monkeypatch):
    monkeypatch.setattr(state, "PLAN_VIEWS", {9})
    monkeypatch.setattr(state, "PEN_PATH", None)
    monkeypatch.setattr(state, "GRID_TYPES", {3: grids.GridType(0.0, None, dashes=(8.0, 2.0))})
    v = SimpleNamespace(view_id=9, view_basis=((1, 0, 0), (0, 1, 0), (0, 0, 1)), view_origin=(0, 0, 0), crop=(0, 0, 100, 100),
                        scale=1 / 72 / 12, offset=(0, 0), hidden_elements=frozenset(), halftones=frozenset())
    page = pdf.new_document().new_page(width=100, height=100)
    annotate.draw_grids(page, [v], [grids.Grid(1, "A", (20.0, 50.0), (80.0, 50.0), 3)])
    ends, middle = pdf.page_drawings(page)
    runs = sorted((i[1].x, i[2].x) for d in (ends, middle) for i in d["items"])
    assert [x for run in runs for x in run] == pytest.approx([20, 24, 24, 76, 76, 80], abs=0.01)  # (60 - 6 x 10 + 8) / 2 = 4
    assert middle["dashes"] == "[ 8 2 ] 8"  # from its gap


def test_a_patterned_line_is_cut_by_the_masks_over_it_before_its_pattern_is_laid():
    mask = families.Styled([(4, -1), (6, -1), (6, 1), (4, 1)])
    mask.fill, mask.rings = (1, 1, 1), [list(mask)]
    black = families.Styled([(0, 0), (9, 0)])
    masks = annotate._masks([(lambda p: (p[0] / 864, p[1] / 864), [mask, black])])
    pieces = annotate._uncovered(np.array([(0.0, 0.0), (10.0, 0.0)]), masks)
    assert [x for p in pieces for x in p[:, 0]] == pytest.approx([0, 4, 6, 10]) and len(pieces) == 2
    [whole] = annotate._uncovered(np.array([(0.0, 5.0), (10.0, 5.0)]), masks)
    assert whole.tolist() == [[0, 5], [10, 5]]


def test_a_grids_name_is_set_as_its_heads_label(monkeypatch):
    # an MEP model's Verdana heads, of Width Factor 0.8, printed 2.5 pt to the side at their full width
    monkeypatch.setattr(state, "PLAN_VIEWS", {9})
    monkeypatch.setattr(state, "PEN_PATH", None)
    v = SimpleNamespace(view_id=9, view_basis=((1, 0, 0), (0, 1, 0), (0, 0, 1)), view_origin=(0, 0, 0), crop=(0, 0, 100, 100),
                        scale=1 / 72 / 12, offset=(0, 0), hidden_elements=frozenset(), halftones=frozenset())

    def name(**kw):
        monkeypatch.setattr(state, "GRID_TYPES", {3: grids.GridType(0.0, None, head_half=(0.02, 0.02), size_ft=0.01, **kw)})
        doc = pdf.new_document()
        annotate.draw_grids(doc.new_page(width=100, height=100), [v], [grids.Grid(1, "AB", (40.0, 50.0), (80.0, 50.0), 3)])
        [spans] = [ln["spans"] for b in pdf.open_document(pdf.finished_bytes(doc, []))[0].get_text("rawdict")["blocks"] for ln in b.get("lines", [])]
        (ax, y), (bx, _y) = (c["origin"] for s in spans for c in s["chars"])
        return ax, bx - ax, y
    x, wide, y = name()
    narrow_x, narrow, _y = name(width_factor=0.8)
    assert narrow == pytest.approx(0.8 * wide, abs=0.05) and narrow_x > x  # still centred
    moved_x, _wide, moved_y = name(label_at=(2 / 864, 3 / 864))
    assert (moved_x - x, moved_y - y) == pytest.approx((2, -3), abs=0.01)


@pytest.mark.parametrize("end_length", [0.0, 70.87 / 864])
def test_a_grid_is_cut_an_inch_past_the_crop_whatever_its_types_end_segment(monkeypatch, end_length):
    monkeypatch.setattr(state, "PLAN_VIEWS", {9})
    monkeypatch.setattr(state, "PEN_PATH", None)
    monkeypatch.setattr(state, "GRID_TYPES", {3: grids.GridType(end_length, None)})
    v = SimpleNamespace(view_id=9, view_basis=((1, 0, 0), (0, 1, 0), (0, 0, 1)), view_origin=(0, 0, 0), crop=(100, 0, 200, 100),
                        scale=1 / 864, offset=(0, 0), hidden_elements=frozenset(), halftones=frozenset())
    page = pdf.new_document().new_page(width=300, height=100)
    annotate.draw_grids(page, [v], [grids.Grid(1, "A", (0.0, 50.0), (299.0, 50.0), 3)])
    [line] = pdf.page_drawings(page)
    assert (line["rect"].x0, line["rect"].x1) == pytest.approx((100 - 72.56, 200 + 72.56), abs=0.6)
