import pytest

from rvt_prt.metrics import bench


@pytest.fixture(autouse=True, scope="session")
def _no_print_records(tmp_path_factory):
    """Prints made by the tests are not appended to bench/prints.jsonl (the print-time record)."""
    log = bench.LOG
    bench.LOG = tmp_path_factory.mktemp("bench") / "prints.jsonl"
    yield
    bench.LOG = log


@pytest.fixture
def not_installed(monkeypatch):
    """As on a machine without the fonts a model names: text laid out by what Revit's prints showed."""
    from rvt_prt.model import gdi
    monkeypatch.setattr(gdi, "exact", lambda font: False)
    monkeypatch.setattr(gdi, "line_height", lambda font, size_pt: None)
