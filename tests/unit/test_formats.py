"""Unit tests for a print in several formats at once (print -f pdf,dwfx,dxf; api.format_output)."""
import pathlib

from rvt_prt import cli
from rvt_prt.api import format_output


def test_a_folder_takes_every_format_and_a_file_its_own_with_the_others_beside_it():
    fmts = ("pdf", "dwfx", "dxf")
    assert [format_output("issue", f, fmts) for f in fmts] == [(pathlib.Path("issue"), True)] * 2 + \
        [(pathlib.Path("issue"), False)]
    assert [format_output("issue/set.pdf", f, fmts) for f in fmts] == [
        (pathlib.Path("issue/set.pdf"), False), (pathlib.Path("issue/set.dwfx"), False), (pathlib.Path("issue/set"), False)]
    assert format_output("issue/set.dwfx", "pdf", ("pdf",)) == (pathlib.Path("issue/set.dwfx"), True)  # not a format of the print's: a folder
    assert format_output("sheets.pdf", "pdf", ("pdf",)) == (pathlib.Path("sheets.pdf"), False)


def test_an_unknown_format_is_said_before_the_model_is_read(tmp_path, capsys):
    assert cli.main(["print", str(tmp_path / "missing.rvt"), "-q", "-f", "pdf,svg"]) == 2
    assert "no such format: svg" in capsys.readouterr().err
