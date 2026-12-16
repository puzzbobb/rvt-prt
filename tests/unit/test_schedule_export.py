"""Unit tests for schedules as data: schedules.tables and the `schedules` command."""
import csv
import json
from dataclasses import dataclass

from rvt_prt import cli
from rvt_prt.elements import schedules


@dataclass
class Sheet:
    number: str
    view_id: int


SHEETS = [Sheet("A101", 11), Sheet("A102", 12), Sheet("A000", 10)]


def placed(sid, name, owner, rows=None, table=None, columns=("Number", "Name")):
    sched = schedules.Schedule(sid, name, [(c, 0.1) for c in columns])
    return schedules.ScheduleOnSheet(sid * 100 + owner, owner, (0.0, 0.0), sched, rows=rows or [], table=table)


def test_a_schedule_on_several_sheets_is_one_table_unless_its_rows_differ():
    rooms = [["101", "Office"], ["102", "Store"]]
    got = schedules.tables([
        placed(1, "Rooms", 12, table=[("row", rooms[0]), ("blank", ["", ""]), ("row", rooms[1]), ("total", ["Grand total: 2", ""])]),
        placed(1, "Rooms", 11, table=[("row", rooms[0]), ("blank", ["", ""]), ("row", rooms[1]), ("total", ["Grand total: 2", ""])]),
        placed(2, "Revisions", 11, rows=[["1", "Issued"]]),
        placed(2, "Revisions", 12, rows=[["1", "Issued"], ["2", "Revised"]]),
        placed(2, "Revisions", 10, rows=[]),  # a sheet with none: nothing to export
        placed(3, "Sheet Index", 10, rows=[["", ""], ["A101", "Plan"]]),  # Revit's blank first row
    ], SHEETS)
    assert [(t.name, t.sheets, len(t.rows)) for t in got] == [
        ("Revisions", ["A101"], 1), ("Revisions", ["A102"], 2), ("Rooms", ["A101", "A102"], 3), ("Sheet Index", ["A000"], 1)]
    rooms_table = got[2]
    assert rooms_table.columns == ["Number", "Name"]
    assert rooms_table.rows == rooms + [["Grand total: 2", ""]]
    assert rooms_table.kinds == ["row", "row", "total"]


class Model:
    def __init__(self, tables):
        self._tables = tables
        self.sheets = SHEETS

    def schedules(self):
        return self._tables

    def select_sheets(self, where):
        return self.sheets


def run(monkeypatch, capsys, tables, *argv):
    import rvt_prt.api
    monkeypatch.setattr(rvt_prt.api, "RevitModel", lambda path: Model(tables))
    assert cli.main(["schedules", "model.rvt", *argv]) == 0
    return capsys.readouterr().out


TABLES = [schedules.Table("Revisions", ["A101"], ["No.", "Date"], [["1", "01/02"]], ["row"]),
          schedules.Table("Revisions", ["A102"], ["No.", "Date"], [["1", "01/02"], ["2", "03/04"]], ["row", "row"]),
          schedules.Table("Rooms/Areas", ["A101", "A102"], ["Number", "Name"], [["101", "Café, east"]], ["row"])]


def test_each_schedule_is_written_to_its_own_csv_file(monkeypatch, capsys, tmp_path):
    out = run(monkeypatch, capsys, TABLES, "-o", str(tmp_path))
    assert "wrote 3 schedules" in out
    assert sorted(f.name for f in tmp_path.iterdir()) == ["Revisions - A101.csv", "Revisions - A102.csv", "Rooms_Areas.csv"]
    with open(tmp_path / "Rooms_Areas.csv", newline="", encoding="utf-8-sig") as f:
        assert list(csv.reader(f)) == [["Number", "Name"], ["101", "Café, east"]]


def test_schedules_as_json_and_listed(monkeypatch, capsys):
    got = json.loads(run(monkeypatch, capsys, TABLES, "--json"))
    assert got[2] == {"name": "Rooms/Areas", "sheets": ["A101", "A102"], "columns": ["Number", "Name"],
                      "rows": [["101", "Café, east"]], "kinds": ["row"]}
    listed = run(monkeypatch, capsys, TABLES).splitlines()
    assert len(listed) == 3 and listed[1].split()[:3] == ["Revisions", "2", "rows"]
