"""A text note in a type with a Width Factor prints squeezed to it, and wraps so."""
from types import SimpleNamespace

from rvt_prt import pdf
from rvt_prt.elements.annotations import TextNote
from rvt_prt.render.annotate import draw_notes

TEXT = "ALL PIPEWORK SHALL BE INSTALLED IN ACCORDANCE WITH THE SPECIFICATION"


def _chars(text, width_factor, width_in, whole=False):
    """[(char, x of its origin)] per printed line of a 10 pt note `width_in` wide."""
    v = SimpleNamespace(view_basis=((1, 0, 0), (0, 1, 0), (0, 0, 1)), hidden_elements=frozenset(), view_origin=(0, 0, 0), crop=(-10, -10, 10, 10),
                        view_id=7, offset=(0.1, 0.4), scale=1.0)
    note = TextNote(1, 7, (0.0, 0.0, 0.0), text, 10.0, width_in / 12, width_factor=width_factor, whole=whole)
    doc = pdf.new_document()
    page = doc.new_page(width=600, height=400)
    assert draw_notes(page, v, [note]) == 1
    back = pdf.open_document(pdf.finished_bytes(doc, []))  # fonts embedded as a print's are
    # character origins, not line boxes: the text reader's boxes ignore the squeeze
    return [[(c["c"], c["origin"][0]) for s in line["spans"] for c in s["chars"]]
            for b in back[0].get_text("rawdict")["blocks"] for line in b["lines"]]


def test_a_note_of_a_narrower_type_prints_its_text_as_much_narrower():
    span = lambda wf: (lambda ch: ch[-1][1] - ch[0][1])(_chars("ALL PIPEWORK SHALL", wf, 20)[0])
    assert abs(span(0.8) - 0.8 * span(1.0)) < 0.05


def test_a_note_of_a_narrower_type_fits_more_words_on_a_line():
    words = lambda wf: ["".join(c for c, _x in line).split() for line in _chars(TEXT, wf, 3)]
    plain, squeezed = words(1.0), words(0.8)
    assert len(squeezed[0]) > len(plain[0])
    assert sum(squeezed, []) == sum(plain, []) == TEXT.split()


def test_a_note_told_not_to_wrap_runs_past_its_box():
    assert len(_chars(TEXT, 1.0, 3)) > 1
    (line,) = _chars(TEXT, 1.0, 3, whole=True)
    assert "".join(c for c, _x in line).rstrip() == TEXT
