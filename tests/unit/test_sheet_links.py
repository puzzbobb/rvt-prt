"""Unit tests for the links from a plan's elevation and section marks to the viewports of their
views (render.links, pdf.add_links)."""
from dataclasses import dataclass, field

from rvt_prt import pdf
from rvt_prt.render import links
from rvt_prt.render.primitives import PT


@dataclass
class Vp:
    view_id: int
    frame: tuple | None = None
    drafting: bool = False
    marks: list = field(default_factory=list)  # what annotate.datum_marks gives it


@dataclass
class Sheet:
    number: str
    viewports: list
    name: str = ""


def test_an_axis_line_is_one_box_a_diagonal_one_many_small_ones():
    g = links.GROW
    assert links.boxes((1.0, 1.0), (1.0, 2.0)) == [(1.0 - g, 1.0 - g, 1.0 + g, 2.0 + g)]
    diagonal = links.boxes((0.0, 0.0), (1.0, 1.0))
    assert len(diagonal) > 10
    assert all(x1 - x0 < 0.1 and y1 - y0 < 0.1 for x0, y0, x1, y1 in diagonal)
    assert diagonal[0][:2] == (-g, -g) and diagonal[-1][2:] == (1.0 + g, 1.0 + g)
    assert len(links.boxes((0.0, 0.0), (100.0, 100.0))) == 64


def test_marks_link_to_the_first_viewport_of_their_view(monkeypatch):
    monkeypatch.setattr(links, "datum_marks", lambda v: v.marks)
    plan = Vp(1, (0.1, 0.1, 0.5, 0.5), marks=[
        ("circle", ((0.2, 0.2), 0.02), None),
        ("line", ((0.2, 0.22), (0.2, 0.24)), 7),  # an elevation arrow: its view on sheet 2
        ("line", ((0.3, 0.1), (0.3, 0.4)), 8),  # three sections along one line: the first goes
        ("line", ((0.3, 0.1), (0.3, 0.4)), 9),
        ("line", ((0.4, 0.1), (0.4, 0.4)), 99),  # a section on no printed sheet
        ("line", ((0.1, 0.1), (0.2, 0.1)), None),  # a level line
    ])
    first = Sheet("A101", [plan, Vp(8, (0.6, 0.1, 0.9, 0.3))])
    second = Sheet("A201", [Vp(7, (0.1, 0.2, 0.4, 0.6)), Vp(8, (0.5, 0.5, 0.6, 0.6)), Vp(9, (0.7, 0.7, 0.8, 0.8))])
    got = links.sheet_links([first, second])
    assert list(got) == [0]
    (arrow, to_a, at_a), (section, to_s, at_s) = got[0]
    g = links.GROW
    assert arrow == tuple(c * PT for c in (0.2 - g, 0.22 - g, 0.2 + g, 0.24 + g))
    assert (to_a, at_a) == (1, (0.1 * PT, 0.6 * PT))  # the top left of the elevation's viewport
    assert (to_s, at_s) == (0, (0.6 * PT, 0.3 * PT))  # the section's viewport beside the plan
    assert section[0] == (0.3 - g) * PT
    files = links.file_links([first, second])
    assert [t for _b, t, _a in files[0]] == ["A201.pdf", 0]


def test_drafting_views_have_no_links(monkeypatch):
    monkeypatch.setattr(links, "datum_marks", lambda v: v.marks)
    sheet = Sheet("D1", [Vp(1, drafting=True, marks=[("line", ((0.0, 0.0), (0.0, 1.0)), 2)]), Vp(2, (0, 0, 1, 1))])
    assert links.sheet_links([sheet]) == {}


def page(cut=False):
    """A finished one-page document, as a sheet's worker returns it; `cut`: its media box moved
    and cut as render.sheet fits a sheet to its paper, what was drawn staying put."""
    doc = pdf.new_document()
    doc.new_page(width=1224, height=792)
    if cut:
        doc[0].set_mediabox(pdf.Rect(-100, 50, 1124, 742))
    return pdf.finished_bytes(doc, [])


def test_links_land_where_the_pages_drew_their_marks_and_targets():
    joined = pdf.joined_bytes([page(), page(cut=True)], [("A", 1), ("B", 2)],
                              {0: [((100, 200, 110, 260), 1, (300, 500))], 1: [((10, 20, 30, 40), 0, None)]})
    out = pdf.open_document(joined)
    [(rect, to, at)] = pdf.page_links(out[0])
    assert to == 1
    assert [round(c, 2) for c in rect] == [100, 792 - 260, 110, 792 - 200]  # y down from the page's top
    # PDF point (300, 500) on the cut page: 100 in from its left, 742 - 500 down from its top
    assert (round(at.x, 2), round(at.y, 2)) == (400, 242)
    [(rect, to, _at)] = pdf.page_links(out[1])
    assert to == 0 and [round(c, 2) for c in rect] == [110, 742 - 40, 130, 742 - 20]


def test_links_to_other_files_name_them():
    doc = pdf.new_document()
    doc.new_page(width=600, height=400)
    pdf.add_links(doc, {0: [((10, 10, 20, 20), "M-201 - Sections (East).pdf", (50, 300))]})
    out = pdf.open_document(pdf.finished_bytes(doc, [("M-101", 1)]))
    [(_rect, (name, page), _at)] = pdf.page_links(out[0])
    assert (name, page) == ("M-201 - Sections (East).pdf", 0)
