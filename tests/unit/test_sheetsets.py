"""Unit tests for Revit's View/Sheet Sets (model/sheetsets.py, print --set)."""
from rvt_prt import cli
from rvt_prt.api import RevitModel
from rvt_prt.model import layout, sheetsets


def sheet(number, drawing):
    return layout.Sheet(number, "", {}, (1, 1), [], drawing_id=drawing)


def view(label, view_id):
    return layout.Sheet(label, "", {}, (1, 1), [layout.Placed("", label, 0.01, None, (0, 0), 0, view_id=view_id)])


def test_a_sets_drawings_are_its_sheets_and_views():
    s = sheetsets.SheetSet("Issue", (20, 7, 99))
    numbers, views = sheetsets.members(s, [sheet("A101", 7), sheet("A102", 8)], [view("Floor Plan - L1", 1),
                                       view("Section - S1", 2)], {1: 20, 2: 21})
    assert numbers == ["A101"] and [v.number for v in views] == ["Floor Plan - L1"]  # 99: neither, left out


def test_print_set_takes_its_sheets_and_views_and_says_a_set_it_lacks(monkeypatch, capsys, tmp_path):
    got = {}

    class Model:
        sheets, path = [], "model.rvt"
        sheet_sets = {"Issue A": (["A101"], ["Floor Plan - L1"]), "Views": ([], ["Section - S1"])}
        project_parameters, sheet_parameters = {}, {}

        def __init__(self, path):
            pass

        def select_sheets(self, where):
            return []

        def select_views(self, names):
            return names

        def render_to_pdf(self, **kw):
            got.update(kw)
            return {"sheets_count": 1, "views_count": 1, "output": kw["output_path"], "files": [], "elapsed_s": 0}

    monkeypatch.setattr("rvt_prt.api.RevitModel", Model)
    assert cli.main(["print", "m.rvt", "-q", "--set", "issue a", "--sheet", "A102", "-o", str(tmp_path / "o.pdf")]) == 0
    assert got["sheet_numbers"] == ["A102", "A101"] and got["views"] == ["Floor Plan - L1"]
    assert cli.main(["print", "m.rvt", "-q", "--set", "Views", "-o", str(tmp_path / "o.pdf")]) == 0
    assert got["sheet_numbers"] is None and got["views"] == ["Section - S1"]  # views alone: no sheet
    assert cli.main(["print", "m.rvt", "-q", "--set", "Issue B"]) == 1
    assert "no View/Sheet Set \"Issue B\"; it has 'Issue A', 'Views'" in capsys.readouterr().err


def test_a_view_named_exactly_is_not_read_as_a_pattern():
    model = RevitModel.__new__(RevitModel)
    model.path, model._views = "model.rvt", [view("Floor Plan - [Old] L1", 1), view("Floor Plan - O L1", 2)]
    assert [v.number for v in model.select_views(["Floor Plan - [Old] L1"])] == ["Floor Plan - [Old] L1"]
