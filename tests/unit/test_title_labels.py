"""Unit tests for title block labels of several parameters and revision numbers per sheet."""
from rvt_prt.elements import schedules
from rvt_prt.elements.titleblock import LabelPart, label_lines


def test_a_label_shows_each_parameter_on_its_line():
    parts = [LabelPart(1), LabelPart(2, line_break=True), LabelPart(3, line_break=True)]
    values = {1: "Harbour Works", 2: "Phase Two"}
    assert label_lines(parts, values.get) == ["Harbour Works", "Phase Two"]


def test_parts_on_one_line_are_spaced_and_keep_prefix_and_suffix():
    parts = [LabelPart(1, prefix="Rev "), LabelPart(2, suffix=")", spaces=2)]
    assert label_lines(parts, {1: "C", 2: "(draft"}.get) == ["Rev C  (draft)"]
    assert label_lines(parts, {}.get) == []


SEQ_A, SEQ_N = 10, 11
LETTERS = lambda k: ["A", "B"][k % 2] * (k // 2 + 1)
REVS = {1: (1, SEQ_A, "A"), 2: (2, SEQ_A, "B"), 3: (3, SEQ_A, "AA"), 4: (4, SEQ_N, "1")}


def numbers(monkeypatch, per_sheet, ids):
    monkeypatch.setattr(schedules, "_numbering",
                        lambda path: (per_sheet, REVS, {SEQ_A: LETTERS, SEQ_N: lambda k: str(k + 1)}))
    return schedules.sheet_revision_numbers("model.rvt", ids)


def test_per_sheet_numbering_counts_the_sheets_own_revisions(monkeypatch):
    assert numbers(monkeypatch, True, [3, 4]) == {3: "A", 4: "1"}
    assert numbers(monkeypatch, True, [3, 1, 2]) == {1: "A", 2: "B", 3: "AA"}


def test_per_project_numbering_keeps_the_projects_numbers(monkeypatch):
    assert numbers(monkeypatch, False, [3, 4]) == {3: "AA", 4: "1"}
