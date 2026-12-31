"""A text type's Color, by its category's graphics style, prints its notes in it; white and black
print black."""
from types import SimpleNamespace

from rvt_prt import pdf
from rvt_prt.elements.annotations import TextNote
from rvt_prt.elements.titleblock import type_colour
from rvt_prt.render.annotate import draw_notes

GREY = (192 / 255,) * 3


def _colour(rgb):
    """type_colour of a type 10 whose category 11 has the graphics style 12 coloured `rgb`."""
    records = {10: {"m_lineAndTextAttr": {"m_categoryId": {"m_id": {"m_id64": 11}}}},
               11: {"m_gstyleIds": [{"m_id": {"m_id64": 12}}]}}
    return type_colour(lambda eid: records.get(eid) or {}, {12: rgb}.get, 10)


def test_type_colour():
    assert _colour(GREY) == GREY
    assert _colour((1.0, 0.0, 0.0)) == (1.0, 0.0, 0.0)
    assert _colour((0.0, 0.0, 0.0)) is None
    assert _colour((1.0, 1.0, 1.0)) is None  # white prints black
    assert type_colour(lambda eid: {}, {}.get, 10) is None  # no category read


def test_note_prints_in_its_colour():
    v = SimpleNamespace(view_basis=((1, 0, 0), (0, 1, 0), (0, 0, 1)), hidden_elements=frozenset(), view_origin=(0, 0, 0), crop=(-10, -10, 10, 10),
                        view_id=7, offset=(0.1, 0.4), scale=1.0)
    notes = [TextNote(1, 7, (0.0, 0.0, 0.0), "LEVEL 00", 10.0, 2 / 12, colour=GREY),
             TextNote(2, 7, (0.0, -0.2, 0.0), "PLAIN", 10.0, 2 / 12)]
    doc = pdf.new_document()
    page = doc.new_page(width=600, height=400)
    assert draw_notes(page, v, notes) == 2
    back = pdf.open_document(pdf.finished_bytes(doc, []))
    colours = {s["text"]: s["color"] for b in back[0].get_text("dict")["blocks"] for ln in b.get("lines", []) for s in ln["spans"]}
    assert colours == {"LEVEL 00": 0xC0C0C0, "PLAIN": 0}
