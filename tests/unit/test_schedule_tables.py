"""Unit tests for element schedule tables: grouping, number formats and wrapped headings."""
from rvt_prt.elements.schedules import Field, Schedule, SortField, table_rows
from rvt_prt.model import units
from rvt_prt.render.tables import wrap

GROUP, REF, AMPS = 101, 102, 103


def schedule(flags):
    fields = [Field("Group", GROUP, 0.1, True, 0), Field("Ref", REF, 0.1, False, 1),
              Field("Amps", AMPS, 0.1, False, 2, ("kiloamperes", "kA", 1.0))]
    return Schedule(1, "Cables", [("Ref", 0.1), ("Amps", 0.1)], fields=fields,
                    sort=[SortField(0, flags), SortField(1, 0)])


ITEMS = [{GROUP: ("B", "B", None), REF: ("2", "2", None), AMPS: ("", 50000.0, 50000.0)},
         {GROUP: ("A", "A", None), REF: ("3", "3", None), AMPS: ("", 36000.0, 36000.0)},
         {GROUP: ("A", "A", None), REF: ("1", "1", None)}]


def test_a_header_and_blank_line_open_each_group():
    assert table_rows(schedule(0x12), ITEMS) == [
        ("blank", ["", ""]), ("header", ["A", ""]), ("row", ["1", ""]), ("row", ["3", "36 kA"]),
        ("blank", ["", ""]), ("header", ["B", ""]), ("row", ["2", "50 kA"])]


def test_no_footer_without_its_flag():
    kinds = [k for k, _ in table_rows(schedule(0x10), ITEMS)]
    assert kinds == ["blank", "row", "row", "blank", "row"]


def test_numbers_print_in_their_unit_and_accuracy():
    assert units.format_number(100.0, ("amperes", "ampere", 1.0)) == "100 A"
    assert units.format_number(1.0, ("millimeters", "mm", 0.1)) == "304.8 mm"
    assert units.format_number(2.0, ("unknown", "", 1.0)) == "2"


def test_a_heading_wraps_at_spaces_to_its_column():
    assert wrap("CABLE REF", ("Arial", False, False), 10, 40) == ["CABLE", "REF"]
    assert wrap("CSA", ("Arial", False, False), 10, 40) == ["CSA"]


def test_text_sizes_round_up_to_the_half_point():
    from rvt_prt.elements.schedules import CellStyle
    assert [CellStyle("Arial", px).size_pt for px in (12, 18, 9, 18.9, 9.45)] == [12.5, 19, 9.5, 20, 10]
