"""Unit tests for job files (rvt-prt run: batch.py)."""
import json
import subprocess

import pytest

from rvt_prt import batch, cli


def job_file(tmp_path, jobs, settings=None):
    (tmp_path / "m.rvt").write_bytes(b"")
    data = {"rvt-prt jobs": 1, "jobs": jobs}
    if settings is not None:
        data["settings"] = settings
    f = tmp_path / "job.json"
    f.write_text(json.dumps(data))
    return f


def test_a_jobs_settings_go_over_the_files_and_paths_are_from_its_folder(tmp_path):
    (tmp_path / "issue.json").write_text(json.dumps({"rvt-prt print settings": 1, "colour": "grey", "paper": "A3"}))
    f = job_file(tmp_path, [{"model": "m.rvt", "set": "Issue A", "formats": ["pdf", "png"], "output": "out/<d>",
                             "settings": {"colour": "black"}, "jobs": 2},
                            {"name": "own file", "model": "m.rvt", "settings": "issue.json"}], {"paper": "A1"})
    first, second = batch.load(f)
    assert (first.name, first.settings.colour, first.settings.paper) == ("job 1", "black", "A1")
    assert (second.settings.colour, second.settings.paper) == ("grey", "A3")  # a file in their place
    assert first.model == (tmp_path / "m.rvt").resolve() and first.output == str(tmp_path / "out" / "<d>")
    assert batch.command(first, "s.json") == ["print", str(first.model), "-f", "pdf,png", "--settings", "s.json",
                                              "--set", "Issue A", "-o", str(tmp_path / "out" / "<d>"), "-j", "2"]


@pytest.mark.parametrize("jobs, says", [
    ([{"sheets": ["A101"]}], "names no model"),
    ([{"model": "m.rvt", "sheet": ["A101"]}], "no job key sheet"),
    ([{"model": "m.rvt", "formats": ["svg"]}], "no such format svg"),
    ([{"model": "m.rvt", "settings": {"colour": "sepia"}}], "sepia"),
    ([{"model": "m.rvt", "settings": {"colur": "black"}}], "colur"),
    ([], "holds no jobs"),
])
def test_a_job_file_that_cannot_be_is_said_before_anything_prints(tmp_path, capsys, jobs, says):
    f = job_file(tmp_path, jobs)
    with pytest.raises(ValueError, match=says):
        batch.load(f)
    assert cli.main(["run", str(f)]) == 2 and says in capsys.readouterr().err


def test_a_failed_job_is_said_and_the_rest_go_on(tmp_path, monkeypatch, capsys):
    f = job_file(tmp_path, [{"name": "a", "model": "m.rvt"}, {"name": "b", "model": "m.rvt"},
                            {"name": "c", "model": "m.rvt"}])
    ran = []

    def fake(cmd, **kw):
        ran.append(cmd)
        assert json.loads(open(cmd[cmd.index("--settings") + 1]).read())["rvt-prt print settings"] == 1
        return subprocess.CompletedProcess(cmd, 1 if len(ran) == 2 else 0)

    monkeypatch.setattr(subprocess, "run", fake)
    assert cli.main(["run", str(f), "-q"]) == 1
    assert len(ran) == 3
    captured = capsys.readouterr()
    assert "b failed (exit status 1); going on" in captured.err and "2 of 3 jobs printed" in captured.out
    assert [p.name for p in tmp_path.iterdir() if p.name.startswith(".rvt-prt-run-")] == []  # its settings gone
    ran.clear()
    assert cli.main(["run", str(f), "--only", "c"]) == 0 and len(ran) == 1
    assert cli.main(["run", str(f), "--only", "d"]) == 2
