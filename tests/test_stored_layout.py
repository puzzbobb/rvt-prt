"""Notes laid out as Revit laid them out, on any model, without a print of it: Revit stores each
note's height, so how many lines it broke the note into. Set RVT_PRT_SAMPLES to a folder of .rvt
files (Autodesk's sample projects, a practice's own); a rule fitted to one model's prints fails on
the others here."""
import os
import pathlib

import pytest

from rvt_prt.core import objgraph
from rvt_prt.elements import annotations
from rvt_prt.model import gdi
from rvt_prt.render import annotate, text

FOLDER = os.environ.get("RVT_PRT_SAMPLES")
MODELS = sorted(pathlib.Path(FOLDER).rglob("*.rvt")) if FOLDER else []
pytestmark = [pytest.mark.oracle, pytest.mark.skipif(not MODELS, reason="RVT_PRT_SAMPLES names no folder of models")]


def printed_lines(note):
    """The lines draw_notes breaks a plain note into."""
    box, n = (note.width_ft or 0.0) * 864, 0
    for line in note.lines:
        font = (note.family, line[1], line[2])
        whole, slack = annotate._slack(font, note.size_pt)
        fits = text.laid_len(line[0].rstrip(" "), font, note.size_pt) * note.width_factor <= box + whole
        n += 1 if fits or note.whole else len(text.wrap(line[0], box + slack, note.size_pt, font, note.width_factor))
    return n


@pytest.mark.parametrize("model", MODELS, ids=lambda p: p.stem)
def test_notes_have_the_lines_revit_gave_them(model):
    path = str(model)
    stored = {i: g.objects[0].fields["m_height"] * 864 for i, g in objgraph.elements(path, ("TextNote",))}
    asked, wrong = 0, []
    for note in annotations.text_notes(path, path):
        font = (note.family, False, False)
        if not gdi.line_height(font, note.size_pt) or any("\t" in line[0] or line[3] for line in note.lines):
            continue  # its font is not here to measure by, or it is a list
        pitch = text.line_metrics(note.family, note.size_pt)[0]
        asked += 1
        if round(stored[note.element_id] / pitch) != printed_lines(note):
            wrong.append((note.element_id, round(stored[note.element_id] / pitch, 2), printed_lines(note)))
    if not asked:
        pytest.skip("no plain notes in an installed font")
    # one a model may differ: 2015 and 2016's basic sample breaks a note of ten a line sooner than later Revits
    assert len(wrong) <= max(1, 0.05 * asked), f"{len(wrong)} of {asked}: {wrong[:8]}"
