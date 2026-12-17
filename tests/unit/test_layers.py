"""Unit tests for PDF layers (render/layers.py, pdf.layer, pdf.order_layers)."""
import numpy as np

from rvt_prt import pdf
from rvt_prt.render import layers, state


def one_page(name_of_line, text_layer=True):
    doc = pdf.new_document()
    page = doc.new_page(width=200, height=200)
    ops = [(np.array([[10.0, 100.0]]), np.array([[10.0, 10.0]]), (0, 0, 0), 0.5, 1, None),
           (np.array([[10.0, 10.0]]), np.array([[20.0, 120.0]]), (0, 0, 1), 0.5, 1, None)]
    layers.stroke(page, ops, [name_of_line, "Other model lines"])
    with layers.of(page, layers.TEXT if text_layer else layers.TAGS):
        pdf.insert_text(page, pdf.Point(20, 150), "Level 1", fontsize=10)
    return doc


def test_without_layers_nothing_is_marked(monkeypatch):
    monkeypatch.setattr(state, "LAYERS", False)
    doc = one_page("Walls")
    assert b"BDC" not in b"".join(doc.xref_stream(x) for x in doc[0].get_contents())
    assert not doc.get_ocgs()


def test_layers_hide_what_they_hold_and_are_one_per_name_when_joined(monkeypatch):
    monkeypatch.setattr(state, "LAYERS", True)
    pages = [pdf.finished_bytes(one_page("Walls"), [], layer_order=layers.order),
             pdf.finished_bytes(one_page("Doors", text_layer=False), [], layer_order=layers.order)]
    doc = pdf.open_document(pdf.joined_bytes(pages, [("A101", 1), ("A102", 2)], layer_order=layers.order))
    ui = doc.layer_ui_configs()
    assert [(u["text"], u["depth"]) for u in ui] == [
        ("Model categories", 0), ("Doors", 1), ("Walls", 1), ("Other model lines", 1), ("Text", 0), ("Tags", 0)]
    assert len(doc.get_ocgs()) == 5  # "Other model lines" once, not once per page
    assert len(pdf.page_drawings(doc[0])) == 2 and pdf.page_text(doc[0]).strip() == "Level 1"
    for u in ui:
        if u["text"] in ("Walls", "Text"):
            doc.set_layer_ui_config(u["number"], 2)  # off
    assert len(pdf.page_drawings(doc[0])) == 1 and not pdf.page_text(doc[0]).strip()
    assert len(pdf.page_drawings(doc[1])) == 2  # its Doors and other lines still on


def test_unnamed_categories_share_a_layer():
    assert layers.category(-2008010) == "Duct Fitting"
    assert layers.category(-2000042) == layers.category(-2009030) == "Other model lines"
