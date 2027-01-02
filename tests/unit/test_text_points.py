"""A text type's size in points (annotations.points), and how far a note's line may run over its box."""
from types import SimpleNamespace

import pytest

from rvt_prt import pdf
from rvt_prt.elements.annotations import TextNote, points
from rvt_prt.render import annotate
from rvt_prt.render.text import true_len

ARIAL = ("Arial", False, False)


@pytest.mark.parametrize("family, mm, half_points", [
    ("Verdana", 1.8, 14), ("Verdana", 2.5, 20), ("Verdana", 3.5, 27), ("Verdana", 5.0, 39), ("Verdana", 7.0, 55), ("Verdana", 30.0, 234),
    ("Georgia", 2.38125, 20), ("Arial", 2.38125, 19), ("Trebuchet MS", 6.35, 50), (None, 2.38125, 19)])
def test_a_size_is_the_cap_height_of_its_own_font(family, mm, half_points):
    assert points(mm / 304.8, family) == half_points / 2


def _lines(text, size, over):
    """The lines a note prints in, its text `over` points wider than its box."""
    v = SimpleNamespace(view_basis=((1, 0, 0), (0, 1, 0), (0, 0, 1)), hidden_elements=frozenset(), view_origin=(0, 0, 0), crop=(-10, -10, 10, 10),
                        view_id=7, offset=(0.1, 0.4), scale=1.0)
    page = pdf.new_document().new_page(width=1200, height=400)
    annotate.draw_notes(page, v, [TextNote(1, 7, (0.0, 0.0, 0.0), text, size, (true_len(text, ARIAL, size) - over) / 864)])
    return [" ".join(line.split()) for line in page.get_text().splitlines() if line.strip()]


@pytest.mark.usefixtures("not_installed")
@pytest.mark.parametrize("size", [10.0, 60.0])
def test_a_line_a_little_over_its_box_stays_whole_at_any_size(size):
    assert _lines("OUT OF SCOPE", size, 1.2) == ["OUT OF SCOPE"]
    assert _lines("OUT OF SCOPE", size, 2.5) == ["OUT OF", "SCOPE"]
