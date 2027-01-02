"""metrics.placement: how far our text lies from Revit's."""
import pytest

from rvt_prt import pdf
from rvt_prt.metrics import placement


def _page(tmp_path, name, width, words):
    doc = pdf.new_document()
    page = doc.new_page(width=width, height=200)
    for text, x, y in words:
        page.insert_text((x, y), text, fontsize=10)
    path = tmp_path / name
    path.write_bytes(pdf.finished_bytes(doc, []))
    return pdf.open_document(path)[0]


def test_a_line_is_measured_from_the_nearest_of_its_words(tmp_path):
    ours = _page(tmp_path, "ours.pdf", 300, [("Plant room", 50, 50), ("Riser", 50, 100), ("Only ours", 50, 150)])
    revit = _page(tmp_path, "revit.pdf", 302, [("Plant room", 51.5, 50.25), ("Plant room", 150, 50), ("Riser", 80, 100)])  # a page 2 pt wider
    [(along, across, _font)] = placement.offsets(placement.lines(ours), placement.lines(revit))  # "Riser" is too far to be it
    assert (along, across) == pytest.approx((-0.5, -0.25), abs=0.02)
