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


def test_a_blank_line_parts_groups_and_each_has_its_header():
    assert table_rows(schedule(0x12), ITEMS) == [
        ("header", ["A", ""]), ("row", ["1", ""]), ("row", ["3", "36 kA"]),
        ("blank", ["", ""]), ("header", ["B", ""]), ("row", ["2", "50 kA"])]


def test_no_footer_without_its_flag():
    kinds = [k for k, _ in table_rows(schedule(0x10), ITEMS)]
    assert kinds == ["row", "row", "blank", "row"]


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


def test_a_zero_prints_with_its_unit():
    items = [{GROUP: ("A", "A", None), REF: ("1", "1", None), AMPS: ("", 0.0, 0.0)}]
    assert table_rows(schedule(0), items) == [("row", ["1", "0 kA"])]


def test_only_a_field_that_calculates_totals_is_summed():
    plain, summed = schedule(0x04), schedule(0x04)
    summed.fields[2].total = True
    assert [r for k, r in table_rows(plain, ITEMS) if k == "footer"] == [["", ""], ["", ""]]
    assert [r for k, r in table_rows(summed, ITEMS) if k == "footer"] == [["", "36 kA"], ["", "50 kA"]]


def test_a_symbols_own_empty_value_stands_over_its_types(monkeypatch):
    from types import SimpleNamespace as NS

    from rvt_prt.elements import families, schedules
    ref = lambda i: {"m_id": {"m_id64": i}}
    params = lambda *v: NS(name="FamilyParams", fields={"m_params": [
        {"m_paramId": ref(p), "m_str": t, "m_value": n} for p, t, n in v]})
    graphs = {1: NS(objects=[NS(name="FamilyInstance", fields={"m_masterSymbolId": ref(2)}),
                             NS(name="InstanceInfo", fields={"m_symbolId": ref(3)}), params((REF, "", 0.0), (AMPS, "", 0.0))]),
              2: NS(objects=[NS(name="SymbolInfo", fields={"m_name": "T"})]),
              3: NS(objects=[params((REF, "MCCB", 0.0), (AMPS, "", 800.0), (GROUP, "G", 0.0))])}
    recs = NS(project=None, of=lambda names, doc: [1], graph=graphs.get)
    monkeypatch.setattr(families, "records", lambda path: recs)
    monkeypatch.setattr(families, "documents", lambda path: {9: NS(category=-5, name="F")})
    monkeypatch.setattr(families, "instance_family", lambda recs, iid: 9)
    [row] = schedules._family_items("x", -5)
    assert (row[REF][0], row[AMPS][2], row[GROUP][0]) == ("", 0.0, "G")


def test_rows_sort_by_the_numbers_in_their_text():
    items = [{GROUP: ("A", "A", None), REF: (r, r, None)} for r in ("M10", "M2", "M1", "M9", "", "K3")]
    items.append({GROUP: ("A", "A", None)})
    assert [r[0] for _k, r in table_rows(schedule(0), items)] == ["", "", "K3", "M1", "M2", "M9", "M10"]


def test_a_blank_row_comes_first_where_the_schedule_asks_for_one():
    for flags in (0, 0x12):  # with and without groups
        sched = schedule(flags)
        sched.spacer = True
        assert [k for k, _r in table_rows(sched, ITEMS)][:2] == ["blank", "header" if flags else "row"]


def test_an_area_prints_in_square_metres():
    assert units.format_number(2.3 / 0.09290304, ("squareMeters", "mSup2", 0.01)) == "2.30 m²"


def test_a_sheet_list_keeps_its_filter_and_order():
    from types import SimpleNamespace as NS

    from rvt_prt.elements import schedules
    sheets = [NS(number=n, name="DB " + n, custom={GROUP: g}) for n, g in (("E10", "DBs"), ("E2", "DBs"), ("E1", "Plans"))]
    fields = [Field("No", schedules.SHEET_NUMBER, 0.1, field_id=0), Field("Group", GROUP, 0.1, True, 1)]
    sched = Schedule(1, "Sheets", [("No", 0.1)], fields=fields, sort=[SortField(0, 0)], filters=[(1, 2, "DBs")])
    assert table_rows(sched, [schedules._sheet_item(s) for s in sheets]) == [("row", ["E2"]), ("row", ["E10"])]
