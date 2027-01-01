"""A self-sizing revision table built upwards from its origin (tables.draw_rising)."""
from types import SimpleNamespace as NS

import pytest

from rvt_prt import pdf
from rvt_prt.elements import schedules, titleblock
from rvt_prt.elements.schedules import REVISIONS, CellStyle, Schedule
from rvt_prt.render import state, tables


def _print(monkeypatch, rows, **kw):
    """({text: (x0, baseline from the origin up)}, [each horizontal's height over the origin]) of the table."""
    monkeypatch.setattr(state, "PEN_PATH", None)
    style = lambda al: CellStyle("Verdana", 7.559, halign=al, width_factor=0.8)
    sc = Schedule(1, "<Revision Schedule> 2", [("Rev", 21.56 / 864), ("Description", 159.8 / 864), ("By / Chk", 22.62 / 864)], category=REVISIONS,
                  title_style=style(0), header_styles=[style(1)] * 3, body_styles=[style(0)] * 3, title_height=30 / 864, top_down=False, **kw)
    page = pdf.new_document().new_page(width=400, height=400)
    tables.draw_schedule(page, NS(schedule=sc, rows=rows, table=None, origin=(100 / 864, 100 / 864)))
    spans = [s for b in page.get_text("dict")["blocks"] for ln in b.get("lines", []) for s in ln["spans"]]
    edges = {round(300 - y, 2) for d in page.get_drawings() for it in d["items"] if it[0] == "re" for y in (it[1].y0, it[1].y1)}
    return {s["text"].strip(): (s["origin"][0], 300 - s["origin"][1]) for s in spans if s["text"].strip()}, sorted(edges)


def test_its_title_header_gap_and_rows_stand_where_revit_prints_them(monkeypatch):
    # an MEP model's print: header 30.0 to 50.49 over the table's foot, its row 61.58 to 82.07
    text, edges = _print(monkeypatch, [["P01", "Stage 2 Issue", "EC /CK"]], title="Revision Schedule", spacer=True)
    assert edges == pytest.approx([0, 30.0, 50.49, 61.58, 82.07], abs=0.03)
    assert text["Revision Schedule"][1] == pytest.approx(11.63, abs=0.1)
    assert text["Rev"][1] == pytest.approx(41.57, abs=0.1) and text["Chk"][1] == pytest.approx(31.82, abs=0.1)
    assert text["P01"] == (pytest.approx(102.13, abs=0.1), pytest.approx(73.16, abs=0.1))
    assert text["/CK"][1] == pytest.approx(63.41, abs=0.1)  # too long for its column: the row grows


def test_without_a_title_or_rows_it_is_its_header(monkeypatch):
    text, edges = _print(monkeypatch, [])
    assert edges == pytest.approx([0, 20.49], abs=0.03) and "P01" not in text


def test_rows_stack_upwards_the_first_lowest(monkeypatch):
    text, _edges = _print(monkeypatch, [["P01", "a", ""], ["P02", "b", ""]])
    assert text["P02"][1] > text["P01"][1] > text["Rev"][1]


def test_without_rows_no_gap_is_ruled_over_its_header(monkeypatch):
    # an MEP model's sheets with no revisions: Revit's print ends at the header
    _text, edges = _print(monkeypatch, [], spacer=True)
    assert edges == pytest.approx([0, 20.49], abs=0.03)


def test_a_cells_line_runs_to_its_columns_far_side(monkeypatch):
    # an MEP model's print: 1.6 points over the inset there, and its row still one line high
    text, edges = _print(monkeypatch, [["P01", "a", "JK /IH"]])
    assert "JK /IH" in text and edges == pytest.approx([0, 20.49, 20.49 + 10.74], abs=0.1)


def test_a_columns_cells_take_its_fields_own_alignment(monkeypatch):
    # an MEP model's revision table: the numbers centred, the descriptions to the left
    obj = lambda name, **fields: NS(name=name, fields=fields)
    ref = lambda i: {"m_id": {"m_id64": i}}
    fields = lambda heading, style, **kw: obj("ScheduleField", m_columnHeading=heading, m_columnWidth=0.1, m_paramElemId=ref(-1),
                                               m_oHeaderStyle=4, m_oStyle=style, **kw)
    objects = [obj("DBViewSchedule", m_viewName="Revisions", m_bodyTextTypeId=ref(7), m_headerTextTypeId=ref(7), m_titleTextTypeId=ref(7)),
               obj("ScheduleSchema", m_categoryId=ref(schedules.REVISIONS), m_pFields=[2, 3, 6], m_fieldIds=[]),
               fields("Rev.", 4), fields("Reason", 5), obj("TableCellStyle", m_horizontalAlignment=1),
               obj("TableCellStyle", m_horizontalAlignment=0), fields("Hidden", 4, m_hidden=True)]
    graph = NS(objects=objects, target=lambda i, ptr: ptr)
    monkeypatch.setattr(schedules.objgraph, "elements", lambda path, classes: [(1, graph)])
    monkeypatch.setattr(schedules, "text_fonts", lambda rf, path: {7: ("Arial Narrow", 0.01)})
    monkeypatch.setattr(titleblock, "width_factors", lambda path: {})
    monkeypatch.setattr(schedules, "_number_format", lambda path, g, fo, param: None)
    got = schedules._definitions(None, "model.rvt")[1]
    assert [s.halign for s in got.header_styles] == [1, 1] and [s.halign for s in got.body_styles] == [1, 0]
