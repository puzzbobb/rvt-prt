"""Views printed on their own (print --view): test02's every view, each a page of its own, and each
cropped view the same drawing as its viewport on the sheet. Skipped without oracle/test02 or the
native extension."""
import importlib.util
import pathlib
from collections import Counter

import pytest

from rvt_prt import RevitModel, pdf

MODEL = pathlib.Path(__file__).resolve().parents[2] / "oracle" / "test02" / "TestProject2.rvt"

pytestmark = [pytest.mark.oracle,
              pytest.mark.skipif(importlib.util.find_spec("rvt_prt._native") is None or not MODEL.exists(),
                                 reason="oracle/test02 or the native extension not present")]


def shapes(drawings):
    return Counter((round(d["rect"].width, 1), round(d["rect"].height, 1), tuple(round(c, 2) for c in d.get("color") or ()))
                   for d in drawings)


def test_each_view_alone_draws_what_its_viewport_draws(tmp_path):
    model = RevitModel(MODEL)
    model.render_to_pdf(tmp_path / "views.pdf", views=["*"])
    model.render_to_pdf(tmp_path / "sheet.pdf")
    views, sheet = pdf.open_document(tmp_path / "views.pdf"), pdf.open_document(tmp_path / "sheet.pdf")[0]
    at = {name: i for i, name in pdf.toc(views).items()}
    assert sorted(at) == sorted(v.number for v in model.views) and len(at) == 10
    assert {"Floor Plan - Level 1", "Ceiling Plan - Level 1", "Elevation - Elevation 1 - a", "Section - Section 1 Fine",
            "3D View - {3D}"} <= set(at)
    H, on_sheet = sheet.rect.height, pdf.page_drawings(sheet)
    cropped = 0
    for vp in model.sheets[0].viewports:
        label = next(v.number for v in model.views if v.viewports[0].view_id == vp.view_id)
        alone = shapes(pdf.page_drawings(views[at[label]]))
        assert alone, label
        x0, y0, x1, y1 = (c * 864 for c in vp.frame)  # sheet feet to points
        if x1 - x0 > 10_000:  # crop off: its frame is the whole sheet
            continue
        box = pdf.Rect(x0 - 1, H - y1 - 1, x1 + 1, H - y0 + 1)
        inside = shapes([d for d in on_sheet if box.contains(d["rect"])])
        assert not inside - alone, label  # all the viewport draws, the view alone draws
        cropped += 1
    assert cropped == 7
