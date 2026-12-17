"""Unit tests for sheet parameters by name and the --where filters that select sheets by them."""
import types

import pytest

from rvt_prt.model import sheetparams
from rvt_prt.model.layout import Sheet

DEFS = {101: ("Sheet Group", "ParamDefString"), 102: ("Sheet Sort", "ParamDefString"),
        103: ("For Tender", "ParamDefYesNo"), 104: ("Drawn By", "ParamDefString")}


def _sheet(number, name, scheduled=True, custom=None, **fields):
    return Sheet(number, name, {"number": number, **fields}, (3.5, 2.5), scheduled=scheduled, custom=custom or {})


def test_built_in_parameters_first_then_project_ones_by_name():
    s = _sheet("A101", "First Floor Plan", drawn_by="APF", issue_date="08/28/22",
               custom={102: "070", 101: "Architectural", 103: 1, 999: "no definition"})
    p = sheetparams.of(s, DEFS)
    assert list(p)[:4] == ["Sheet Number", "Sheet Name", "Appears In Sheet List", "Sheet Issue Date"]
    assert p["Sheet Number"] == "A101" and p["Appears In Sheet List"] == "Yes"
    assert p["Drawn By"] == "APF" and p["Checked By"] == ""
    assert list(p)[-3:] == ["For Tender", "Sheet Group", "Sheet Sort"]
    assert p["For Tender"] == "Yes" and p["Sheet Sort"] == "070"
    assert "no definition" not in p.values()


def test_the_current_revision_is_the_sheets_latest():
    revs = [("A", "01/02/24", "Tender", "Client", "APF"), ("B", "03/04/24", "Construction", "", "EO")]
    p = sheetparams.of(_sheet("A1", "x"), DEFS, revs)
    assert [p[n] for n in sheetparams.REVISION] == ["B", "03/04/24", "Construction", "", "EO"]
    assert all(sheetparams.of(_sheet("A2", "y"), DEFS)[n] == "" for n in sheetparams.REVISION)


def test_a_project_parameter_does_not_take_a_built_in_name():
    p = sheetparams.of(_sheet("A1", "x", drawn_by="APF", custom={104: "someone else"}), DEFS)
    assert p["Drawn By"] == "APF"


@pytest.mark.parametrize("text, parsed", [
    ("Sheet Group=Architectural", ("Sheet Group", "=", "Architectural")),
    (" Sheet Group != General ", ("Sheet Group", "!=", "General")),
    ("Sheet Name~plan", ("Sheet Name", "~", "plan")),
    ("Drawn By=", ("Drawn By", "=", "")),
    ("Note=a=b", ("Note", "=", "a=b")),
])
def test_filters_parse(text, parsed):
    assert sheetparams.parse(text) == parsed


@pytest.mark.parametrize("text", ["Sheet Group", "=Architectural", ""])
def test_a_filter_without_a_name_and_operator_is_refused(text):
    with pytest.raises(ValueError, match="NAME=VALUE"):
        sheetparams.parse(text)


PARAMS = {"Sheet Number": "A101", "Sheet Name": "First Floor Plan", "Appears In Sheet List": "Yes",
          "Sheet Group": "Architectural", "Drawn By": ""}


@pytest.mark.parametrize("text, hit", [
    ("Sheet Group=Architectural", True),
    ("sheet group=ARCHITECTURAL", True),  # names and values in any case
    ("Sheet Group=Arch*", True),
    ("Sheet Group=Arch", False),  # = is the whole value
    ("Sheet Number=A10?", True),
    ("Sheet Group!=General", True),
    ("Sheet Group!=Arch*", False),
    ("Sheet Name~floor", True),
    ("Sheet Name~ceiling", False),
    ("Appears In Sheet List=yes", True),
    ("Appears In Sheet List=true", True),
    ("Appears In Sheet List=0", False),
    ("Drawn By=", True),  # no value is ""
    ("Sheet Sort=", True),  # a parameter the sheet does not have is ""
    ("Drawn By!=", False),
])
def test_filters_match(text, hit):
    assert sheetparams.matches(PARAMS, sheetparams.parse(text)) is hit


def _sheets():
    sheets = [_sheet("A101", "First Floor Plan", custom={101: "Architectural"}),
              _sheet("G101", "Life Safety Plan", custom={101: "General"}),
              _sheet("SD101", "First Floor Plan", scheduled=False)]
    return sheets, {s.number: sheetparams.of(s, DEFS) for s in sheets}


def test_every_filter_must_hold():
    sheets, params = _sheets()
    pick = sheetparams.select(sheets, params, ["Sheet Name~plan", "Appears In Sheet List=Yes"])
    assert [s.number for s in pick] == ["A101", "G101"]
    pick = sheetparams.select(sheets, params, ["Sheet Name~plan", "Sheet Group!=General", "Appears In Sheet List=Yes"])
    assert [s.number for s in pick] == ["A101"]
    assert sheetparams.select(sheets, params, []) == sheets


def test_a_misspelt_name_is_an_error_naming_the_parameters_there_are():
    sheets, params = _sheets()
    with pytest.raises(LookupError, match="'Sheet Grup'.*Sheet Group"):
        sheetparams.select(sheets, params, ["Sheet Grup=Architectural"])


def test_a_known_parameter_no_sheet_has_a_value_for_is_not_an_error():
    sheets, params = _sheets()
    pick = sheetparams.select(sheets, params, ["For Tender=Yes"], known=["For Tender"])
    assert pick == []


def test_a_file_name_from_its_fields():
    params = {"Sheet Number": "M101", "Sheet Name": "Level 1 / Ductwork", "Current Revision": "C2",
              "Current Revision Date": "15/11/22", "Drawn By": "AB"}
    name = lambda t: sheetparams.file_name(t, params, "2026-12-17")  # noqa: E731
    assert name("<s> - <sn>") == "M101 - Level 1 _ Ductwork"
    assert name("<s>_<r> <d>") == "M101_C2 2026-12-17"
    assert name("<S> <drawn by> rev <rd>") == "M101 AB rev 15_11_22"  # any parameter, in any case
    with pytest.raises(LookupError, match="Sheet Colour"):
        name("<s> <Sheet Colour>")


def test_a_field_with_no_value_leaves_no_dangling_dash_and_names_stay_apart():
    params = {"A101": {"Sheet Number": "A101", "Sheet Name": "", "Current Revision": ""},
              "A102": {"Sheet Number": "A102", "Sheet Name": "Plan", "Current Revision": ""}}
    sheets = [types.SimpleNamespace(number=n, name=p["Sheet Name"]) for n, p in params.items()]
    assert sheetparams.file_names("<s> - <sn>", sheets, params, "") == {"A101": "A101", "A102": "A102 - Plan"}
    assert sheetparams.file_names("<s>_<r> <sn>", sheets, params, "") == {"A101": "A101", "A102": "A102 Plan"}
    assert sheetparams.file_names("<r> issue", sheets, params, "") == {"A101": "issue", "A102": "issue (2)"}


def test_dates_folders_and_invalid_characters_in_names():
    import datetime
    when = datetime.datetime(2026, 3, 7, 9, 5, 2)
    assert sheetparams.date_text(when) == "2026-03-07"
    assert sheetparams.date_text(when, "yy-MM-dd") == "26-03-07"
    assert sheetparams.date_text(when, "d MMM yyyy HH.mm") == "7 Mar 2026 09.05"
    project = {"Project Number": "P/12", "Project Name": "Tower", "Client Name": "", "Project Issue Date": ""}
    params = {"Sheet Number": "M101", "Sheet Name": "Plan: L1", "Current Revision": ""}
    assert sheetparams.file_name("<pn>-<s> <sn>", {**project, **params}, "26-03-07") == "P_12-M101 Plan_ L1"
    assert sheetparams.file_name("<pn>-<s> <sn>", {**project, **params}, "", invalid="") == "P12-M101 Plan L1"
    assert sheetparams.folder_name("out/<pn>/<Project Name> <d>", project, "26-03-07") == "out/P_12/Tower 26-03-07"
    with pytest.raises(LookupError, match="Project Colour"):
        sheetparams.folder_name("out/<Project Colour>", project, "")
