"""Unit tests for plot stamps and watermarks (print --stamp, --watermark: pdf.stamp, pdf.watermark,
sheetparams.texts)."""
import math

from rvt_prt import pdf
from rvt_prt.model import layout, sheetparams


def test_a_stamp_and_a_watermark_take_the_sheets_fields_unaltered():
    sheets = [layout.Sheet("A101", "Plans: Level 1", {}, (1, 1))]
    project = {"Project Number": "P-07", "File Name": "model.rvt", "Print Time": "09:41"}
    params = {"A101": {"Sheet Number": "A101", "Sheet Name": "Plans: Level 1", "Current Revision": ""}}
    got = sheetparams.texts("<f> | <s> - <sn> | <d> <t> <r>", sheets, params, "2026-12-17", project)
    assert got == {"A101": "model.rvt | A101 - Plans: Level 1 | 2026-12-17 09:41"}  # the ":" a file name loses kept
    assert sheetparams.file_name("<s> <f>", {"Sheet Number": "A101", **project}, "") == "A101 model.rvt"


def test_the_stamp_sits_at_the_foot_and_the_watermark_along_the_diagonal():
    doc = pdf.new_document()
    page = doc.new_page(width=800, height=400)
    pdf.stamp(page, "model.rvt | A101")
    pdf.watermark(page, "PRELIMINARY – é")  # an en dash Helvetica lacks: "?"
    lines = [line for b in page.get_text("dict")["blocks"] for line in b.get("lines", [])]
    stamp = next(x for x in lines if "A101" in x["spans"][0]["text"])
    assert stamp["bbox"][0] < 12 and stamp["bbox"][3] > 385 and stamp["dir"] == (1.0, 0.0)
    mark = next(x for x in lines if "PRELIMINARY" in x["spans"][0]["text"])
    assert mark["spans"][0]["text"] == "PRELIMINARY ? é"
    dx, dy = mark["dir"]
    assert math.isclose(math.degrees(math.atan2(-dy, dx)), math.degrees(math.atan2(400, 800)), abs_tol=0.5)  # rising
    x0, y0, x1, y1 = mark["bbox"]
    assert abs((x0 + x1) / 2 - 400) < 20 and abs((y0 + y1) / 2 - 200) < 20  # about the centre
