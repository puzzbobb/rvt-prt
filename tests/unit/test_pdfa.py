"""Unit tests for a PDF's document information and PDF/A-2b (print --pdf-info, --pdfa:
pdf.document_info, formats/pdfa.py, render.pool.info)."""
import datetime
import struct
import xml.dom.minidom

from rvt_prt import pdf
from rvt_prt.formats import pdfa
from rvt_prt.model import layout
from rvt_prt.render import pool, state
from rvt_prt.settings import PrintSettings

WHEN = datetime.datetime(2026, 12, 17, 14, 5, 9, tzinfo=datetime.timezone(datetime.timedelta(hours=1)))


def one_page(links=True):
    doc = pdf.new_document()
    for _ in range(2):
        doc.new_page(width=200, height=100)
    pdf.stamp(doc[0], "model.rvt | A101")
    return pdf.open_document(pdf.finished_bytes(doc, [("A101", 1), ("A102", 2)],
                                                {0: [((10, 10, 40, 40), 1, (0, 100))]} if links else None,
                                                info={"date": WHEN, "producer": "rvt-prt", "title": "Tower & Annex",
                                                      "author": "A. Drafter", "keywords": "A101, A102", "pdfa": True}))


def test_the_info_and_its_xmp_agree_and_the_file_carries_what_pdfa_adds():
    doc = one_page()
    meta = doc.metadata
    assert (meta["title"], meta["author"], meta["producer"]) == ("Tower & Annex", "A. Drafter", "rvt-prt")
    assert meta["creationDate"] == meta["modDate"] == "D:20261217140509+01'00'"
    x = xml.dom.minidom.parseString(doc.get_xml_metadata().encode())
    text = lambda tag: x.getElementsByTagName(tag)[0].firstChild.data
    assert (text("pdfaid:part"), text("pdfaid:conformance")) == ("2", "B")
    assert text("xmp:CreateDate") == "2026-12-17T14:05:09+01:00" and text("pdf:Keywords") == "A101, A102"
    assert x.getElementsByTagName("dc:title")[0].getElementsByTagName("rdf:li")[0].firstChild.data == "Tower & Annex"
    intent = doc.xref_get_key(doc.pdf_catalog(), "OutputIntents")[1]
    assert intent.startswith("[")
    xref = int(intent.strip("[]").split()[0])
    assert doc.xref_get_key(xref, "S")[1] == "/GTS_PDFA1"
    profile = doc.xref_stream(int(doc.xref_get_key(xref, "DestOutputProfile")[1].split()[0]))
    assert profile == pdfa.srgb_profile()
    assert [doc.xref_get_key(a[0], "F")[1] for a in doc[0].annot_xrefs()] == ["4"]  # the link prints
    assert all(f[1] != "n/a" for f in doc.get_page_fonts(0))  # every font embedded, the stamp's too


def test_the_srgb_profile_is_a_version_2_display_profile_of_its_length():
    icc = pdfa.srgb_profile()
    size, version, kind, space, pcs = struct.unpack(">I4x4s4s4s4s", icc[:24])
    assert size == len(icc) and version[0] == 2 and (kind, space, pcs) == (b"mntr", b"RGB ", b"XYZ ") and icc[36:40] == b"acsp"
    count = struct.unpack(">I", icc[128:132])[0]
    tags = {icc[132 + 12 * i:136 + 12 * i] for i in range(count)}
    assert {b"desc", b"wtpt", b"rXYZ", b"gXYZ", b"bXYZ", b"rTRC", b"gTRC", b"bTRC", b"cprt"} <= tags


def test_a_sheets_own_file_is_titled_by_it_where_titles_are_filled(monkeypatch):
    sheets = [layout.Sheet("A101", "Plans", {}, (1, 1)), layout.Sheet("A102", "", {}, (1, 1))]
    monkeypatch.setattr(state, "DOC_INFO", {"date": WHEN, "titled": True, "title": "Tower"})
    assert pool.info(sheets[:1])["title"] == "A101 - Plans" and pool.info(sheets[1:])["title"] == "A102"
    assert pool.info(sheets) | {} == {"date": WHEN, "titled": True, "title": "Tower", "keywords": "A101, A102"}
    monkeypatch.setattr(state, "DOC_INFO", {"date": WHEN})
    assert "title" not in pool.info(sheets[:1])


def test_pdfa_keeps_layers_out(monkeypatch):
    PrintSettings.of(layers=True, pdfa=True).apply("pdf")
    assert not state.LAYERS
    PrintSettings().apply("pdf")
