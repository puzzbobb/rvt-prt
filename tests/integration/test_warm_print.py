"""A warm print, its caches built, reads nothing of the file's element records (objgraph._bodies):
reading and inflating them was most of what a warm print spent before drawing. Each print runs
in a process of its own, as a print does, so nothing decoded by the first is held for the second.
Skipped without oracle/test02."""
import pathlib
import subprocess
import sys

import pytest

MODEL = pathlib.Path(__file__).resolve().parents[2] / "oracle" / "test02" / "TestProject2.rvt"

NO_RECORDS = """
import sys
from rvt_prt.core import objgraph
def refused(path):
    raise AssertionError("a warm print read the element records")
objgraph._bodies = refused
from rvt_prt import cli
sys.exit(cli.main(sys.argv[1:]))
"""


def test_a_warm_print_reads_no_element_records(tmp_path):
    if not MODEL.exists():
        pytest.skip("oracle/test02 not present")
    env = {"RVT_PRT_CACHE": str(tmp_path / "cache"), "PATH": "/usr/bin:/bin"}
    args = ["print", str(MODEL), "-o", str(tmp_path / "out")]
    cold = subprocess.run([sys.executable, "-m", "rvt_prt.cli", *args], env=env, capture_output=True, text=True)
    assert cold.returncode == 0, cold.stderr
    warm = subprocess.run([sys.executable, "-c", NO_RECORDS, *args], env=env, capture_output=True, text=True)
    assert warm.returncode == 0, warm.stderr
