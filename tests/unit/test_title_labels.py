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


def test_a_view_title_fills_its_labels_and_drops_empty_ones():
    from rvt_prt.elements.families import FamilyText, VIEW_DETAIL_NUMBER, VIEW_TITLE, view_title_texts
    text = lambda param, sample: FamilyText((0, 0, 0), (0, 1, 0), (1, 0, 0), [(sample, False, False, 0, 0, None)], 10,
                                            "Arial", 0, None, param=param)
    values = {VIEW_DETAIL_NUMBER: "4", VIEW_TITLE: "SECTION THROUGH TANK", 77: ""}
    out = view_title_texts([text(VIEW_DETAIL_NUMBER, "##"), text(VIEW_TITLE, "View Name"), text(77, "Scale"),
                            text(None, "Note")], values.get)
    assert [t.lines[0][0] for t in out] == ["4", "SECTION THROUGH TANK", "Note"]


def test_a_sequences_prefix_stands_before_its_number(monkeypatch):
    monkeypatch.setattr(schedules, "_numbering_read", lambda path: (
        True, {1: (1, 7, "P01"), 2: (2, 7, "P02"), 3: (3, 8, "")}, {7: ([], "P", "", 1, 1, 2), 8: (["A", "B"], "", "-x", 1, 1, 1)}))
    assert schedules.sheet_revision_numbers("prefixed.rvt", [2, 3]) == {2: "P01", 3: "A-x"}
