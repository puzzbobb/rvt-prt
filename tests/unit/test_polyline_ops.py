"""Unit tests for pdf.polyline_ops: the operators a PyMuPDF Shape writes, without the Shape (the
render modules draw leaders, grids and footprints so: render/linework.draw_model, annotate.draw_grids)."""
import pytest

from rvt_prt import pdf


def by_shape(parts, finish):
    page = pdf.new_document().new_page(width=300, height=200)
    shape = page.new_shape()
    for part in parts:
        shape.draw_polyline([pdf.Point(x, y) for x, y in part])
    shape.finish(**finish)
    shape.commit()
    return page.read_contents().split()


def by_ops(parts, **kw):
    page = pdf.new_document().new_page(width=300, height=200)
    pdf.stroke_raw(page, pdf.polyline_ops(page, parts, **kw))
    return page.read_contents().split()


PARTS = [[(10.5, 20.25), (100.125, 20.25), (100.125, 80)], [(100.125, 80), (30, 90)], [(5, 5), (6, 7)]]


@pytest.mark.parametrize("ops, finish", [
    (dict(color=(0, 0, 0), width=0.5), dict(color=(0, 0, 0), width=0.5, closePath=False)),
    (dict(color=(0.2, 0.4, 0.6), width=0.24, close=True), dict(color=(0.2, 0.4, 0.6), width=0.24, closePath=True)),
    (dict(color=(0, 0, 0), width=0.5, fill=(0, 0, 0), close=True), dict(color=(0, 0, 0), fill=(0, 0, 0), width=0.5)),
    (dict(color=(0, 0, 0), width=0.24, fill=(1, 1, 1)), dict(color=(0, 0, 0), fill=(1, 1, 1), width=0.24, closePath=False)),
    (dict(color=(0, 0, 0), width=0.24, dashes="[6 4] 0"), dict(color=(0, 0, 0), width=0.24, dashes="[6 4] 0", lineCap=0, closePath=False)),
    (dict(color=(0, 0, 0), width=0.24, dashes="[] 0"), dict(color=(0, 0, 0), width=0.24, dashes="[] 0", closePath=False)),
])
def test_the_operators_are_a_shapes(ops, finish):
    assert by_ops(PARTS, **ops) == by_shape(PARTS, finish)
