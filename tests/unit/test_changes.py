"""Unit tests for `rvt-prt diff`: what changed between two prints of a model's sheets (changes.py)."""
from rvt_prt import changes, cli, pdf


def sheet(doc, extra_line=False, word="Level 1", stamp="16/12/2026 22:41:15"):
    page = doc.new_page(width=600, height=400)
    shape = page.new_shape()
    shape.draw_line(pdf.Point(50, 50), pdf.Point(250, 50))
    shape.draw_rect(pdf.Rect(300, 100, 400, 200))
    if extra_line:
        shape.draw_line(pdf.Point(50, 300), pdf.Point(120, 300))
    shape.finish(color=(0, 0, 0), width=0.5)
    shape.commit()
    page.insert_text(pdf.Point(60, 80), word, fontsize=10)
    page.insert_text(pdf.Point(450, 380), stamp, fontsize=6)


def printed(path, pages, marks):
    doc = pdf.new_document()
    for kw in pages:
        sheet(doc, **kw)
    path.write_bytes(pdf.finished_bytes(doc, [(m, i + 1) for i, m in enumerate(marks)]))
    return path


def test_the_same_print_has_no_changes(tmp_path):
    a = printed(tmp_path / "a.pdf", [{}, {}], ["A101", "A102"])
    found, written = changes.diff(a, a, tmp_path / "out.pdf")
    assert [(c.number, c.status) for c in found] == [("A101", "same"), ("A102", "same")]
    assert not written and not (tmp_path / "out.pdf").exists()
    assert [p.name for p in tmp_path.iterdir()] == ["a.pdf"]  # its working folder gone


def test_changes_are_clouded_on_the_new_sheet(tmp_path):
    old = printed(tmp_path / "old.pdf", [{}, {}, {}], ["A101", "A102", "A103"])
    new = printed(tmp_path / "new.pdf", [{"extra_line": True, "word": "Level 2"}, {}, {}],
                  ["A101", "A102", "A104"])
    found, written = changes.diff(old, new, tmp_path / "out.pdf")
    got = {c.number: c for c in found}
    assert [(c.number, c.status) for c in found] == [("A101", "changed"), ("A102", "same"), ("A104", "new"),
                                                     ("A103", "removed")]
    # the new line, and the word that changed: two areas far apart
    tops = sorted(round(a.y0) for a in got["A101"].areas)
    assert len(tops) == 2 and tops[0] < 80 < tops[1]  # the word ("1" to "2") above, the line below
    assert written
    out = pdf.open_document(tmp_path / "out.pdf")
    assert pdf.toc(out) == {0: "A101 (2 changes)", 1: "A104 (new)"}
    assert len(pdf.page_drawings(out[0])) == len(pdf.page_drawings(out[1])) + 1  # the clouds, one path


def test_prints_made_apart_differ_at_their_stamps_unless_ignored(tmp_path):
    old = printed(tmp_path / "old.pdf", [{}], ["A101"])
    new = printed(tmp_path / "new.pdf", [{"stamp": "17/12/2026 09:02:44"}], ["A101"])
    found, _w = changes.diff(old, new, tmp_path / "out.pdf")
    assert found[0].status == "changed" and found[0].pieces == 4
    found, written = changes.diff(old, new, tmp_path / "out.pdf", ignore=[r"\d+:\d+:\d+", r"\d+/\d+/\d+"])
    assert found[0].status == "same" and not written


def test_a_folder_of_sheet_files_is_a_print(tmp_path, capsys):
    folder = tmp_path / "sheets"
    folder.mkdir()
    printed(folder / "A101 - Plan.pdf", [{}], ["A101"])
    printed(folder / "A102 - Sections.pdf", [{}], ["A102"])
    new = printed(tmp_path / "new.pdf", [{}, {"extra_line": True}], ["A101", "A102"])
    assert cli.main(["diff", str(folder), str(new), "-o", str(tmp_path / "out.pdf")]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0].split()[:3] == ["A102", "changed:", "1"]
    assert out[-1].startswith("1 of 2 sheets unchanged; wrote")


def test_areas_that_meet_merge_and_a_cloud_closes_around_its_area():
    merged = changes.merged([pdf.Rect(0, 0, 10, 10), pdf.Rect(5, 5, 20, 20), pdf.Rect(100, 100, 110, 110),
                             pdf.Rect(18, 0, 30, 4)])
    assert sorted(tuple(r) for r in merged) == [(0, 0, 30, 20), (100, 100, 110, 110)]
    pts = changes.cloud_points(pdf.Rect(0, 0, 56, 28))
    assert pts[0] == pts[-1]
    xs, ys = [x for x, _y in pts], [y for _x, y in pts]
    assert min(xs) < 0 and max(xs) > 56 and min(ys) < 0 and max(ys) > 28  # bulging outward
