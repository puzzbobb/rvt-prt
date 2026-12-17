"""Unit tests for sheets put on paper (render/placement.py, pdf.place_on_paper)."""
import pytest

from rvt_prt import pdf
from rvt_prt.render import placement, state


def test_paper_sizes_zooms_and_placements_read():
    a1 = placement.paper("a1")
    assert (round(a1[0]), round(a1[1])) == (1684, 2384)
    assert placement.paper("36x24in") == (36 * 72, 24 * 72)
    assert placement.paper("420 x 297") == pytest.approx((420 * 72 / 25.4, 297 * 72 / 25.4))  # mm without a unit
    assert placement.zoom("fit") is None and placement.zoom("50%") == 0.5
    assert placement.offset("center") is None and placement.offset("10mm,0.5in") == pytest.approx((10 * 72 / 25.4, 36))
    for bad in (lambda: placement.paper("B7"), lambda: placement.zoom("big"), lambda: placement.offset("10mm"),
                lambda: placement.check(None, "sideways", None, None)):
        with pytest.raises(ValueError):
            bad()


def test_fit_to_page_centres_and_a_zoom_sits_at_its_offset():
    (w, h), m = placement.matrix((10, 20, 110, 70), (300, 300), None, None)  # 100 x 50 on 300 x 300: x3
    assert (w, h) == (300, 300) and m == (3.0, 0.0, 0.0, 3.0, -30.0, 75.0 - 60.0)
    _size, m = placement.matrix((0, 0, 100, 50), (300, 300), 0.5, (20, 30))
    assert m == (0.5, 0.0, 0.0, 0.5, 20, 30)


def test_a_placed_pages_drawing_and_links_move_together(monkeypatch):
    doc = pdf.new_document()
    for _ in range(2):
        page = doc.new_page(width=400, height=200)
        shape = page.new_shape()
        shape.draw_rect(pdf.Rect(100, 50, 140, 90))  # y down: PDF space y 110 to 150
        shape.finish(color=(0, 0, 0), width=1)
        shape.commit()
    monkeypatch.setattr(state, "PAPER", ("200x200pt", "auto", "50", "center"))
    placement.place(doc[0])
    joined = pdf.open_document(pdf.joined_bytes([pdf.finished_bytes(doc, [])], [("A101", 1), ("A102", 2)],
                                                {0: [((100, 110, 140, 150), 1, (100, 150))]}))
    page = joined[0]
    assert tuple(page.rect) == (0, 0, 200, 200)  # the paper, landscape as the sheet: square stays square
    drawn = pdf.page_drawings(page)[0]["rect"]
    assert tuple(round(v, 3) for v in drawn) == (50.0, 75.0, 70.0, 95.0)  # half size, the sheet centred
    (box, to, at), = pdf.page_links(page)
    assert tuple(round(v, 3) for v in box) == (50.0, 75.0, 70.0, 95.0) and to == 1


def test_a_rasterised_page_is_images_in_strips_drawing_as_before_its_links_kept(monkeypatch):
    doc = pdf.new_document()
    page = doc.new_page(width=400, height=200)
    shape = page.new_shape()
    shape.draw_rect(pdf.Rect(100, 50, 140, 90))
    shape.finish(color=(1, 0, 0), width=2)
    shape.commit()
    page.insert_text(pdf.Point(200, 100), "Level 1", fontsize=12)
    monkeypatch.setattr(state, "PAPER", ("200x200pt", "auto", "50", "center"))
    placement.place(page)
    before = pdf.rasterise(page, 72).astype(int)
    pdf.rasterise_page(page, 144, strip_pixels=400 * 2 * 50)  # 50 rows of 400 pt at 2x: 4 strips
    after = pdf.rasterise(page, 72).astype(int)
    assert not pdf.page_drawings(page) and not pdf.page_text(page).strip()
    assert len(page.get_images()) == 4 and tuple(page.rect) == (0, 0, 200, 200)
    assert abs(after - before).mean() < 2 and after[:, :, 1].min() < 100  # the red rectangle, no seams between strips
    joined = pdf.open_document(pdf.joined_bytes([pdf.finished_bytes(doc, [])], [("A101", 1)],
                                                {0: [((100, 110, 140, 150), 0, (100, 150))]}))
    (box, _to, _at), = pdf.page_links(joined[0])
    assert tuple(round(v, 3) for v in box) == (50.0, 75.0, 70.0, 95.0)  # the placement kept for links
    pdf.rasterise_page(joined[0], 36, grey=True)
    assert pdf.open_document(joined.tobytes())[0].get_images()[0][5] == "DeviceGray"
